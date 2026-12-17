"""
Callable tool registry for the GilaniAI tutor agent loop.

Exposes the exact tools referenced by the Tutor system prompt:
  - searchWeb: live web verification via Tavily (enabled when TAVILY_API_KEY is set)
  - evaluateCode: sandboxed Python/JS execution via Judge0 (enabled when JUDGE0_API_KEY is set)
  - searchCurriculumNotes: pgvector RAG retrieval over the student's uploaded notes
"""

from __future__ import annotations

import ast
import asyncio
import re
import uuid
from typing import Any

from api.ai.base import ToolDefinition
from api.ai.tools.grounding import execute_code_sandboxed, execute_web_search
from api.core.config import settings
from api.services.knowledge_service import KnowledgeService


def build_tutor_tools(
    *,
    user_id: uuid.UUID,
    knowledge_svc: KnowledgeService,
    has_notes: bool = True,
) -> dict[str, ToolDefinition]:
    """Build the per-request callable tool map bound to the authenticated student."""
    tools: dict[str, ToolDefinition] = {}

    if has_notes:

        async def _search_curriculum_notes(query: str, limit: int = 5) -> dict[str, Any]:
            # Tool retrieval owns a short-lived session so an LLM stream never pins
            # the request's primary database connection while waiting for tokens.
            from api.db.session import async_session_factory

            async with async_session_factory() as session:
                rag = await KnowledgeService(session).retrieve_context(
                    user_id=user_id,
                    query=query[:500],
                    limit=max(1, min(limit, 10)),
                )
            return {
                "found": bool(rag.chunks),
                "content": rag.formatted or "No matching curriculum notes found.",
                "chunkCount": len(rag.chunks),
            }

        tools["searchCurriculumNotes"] = ToolDefinition(
            name="searchCurriculumNotes",
            description=(
                "Search the student's uploaded curriculum notes and revision documents "
                "for relevant excerpts, formulas, or syllabus points."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query describing the topic or concept to look up.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum note chunks to return (1-10).",
                    },
                },
                "required": ["query"],
            },
            handler=_search_curriculum_notes,
        )

    if settings.tavily_api_key.strip():

        async def _search_web(query: str, max_results: int = 5) -> dict[str, Any]:
            text, sources = await execute_web_search(
                query,
                max_results=max(1, min(max_results, 8)),
            )
            return {
                "content": text or "No verified web results returned.",
                "sources": sources,
            }

        tools["searchWeb"] = ToolDefinition(
            name="searchWeb",
            description=(
                "Search the live web for verified syllabus guidelines, KNEC/KICD/Cambridge "
                "details, dates, constants, statistics, or current references."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Targeted web search query.",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum search results (1-8).",
                    },
                },
                "required": ["query"],
            },
            handler=_search_web,
        )

    async def _evaluate_code(code: str, language: str = "python") -> dict[str, Any]:
        output = await execute_code_sandboxed(code, language=language)
        return {"output": output or "Execution returned no output."}

    tools["evaluateCode"] = ToolDefinition(
        name="evaluateCode",
        description=(
            "Execute Python or JavaScript code in a sandbox to compute exact mathematical "
            "answers or verify code snippets before explaining them."
        ),
        parameters={
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "Source code to run.",
                },
                "language": {
                    "type": "string",
                    "enum": ["python", "javascript"],
                    "description": "Runtime language ('python' or 'javascript').",
                },
            },
            "required": ["code"],
        },
        handler=_evaluate_code,
    )

    async def _solve_symbolic_math(expression: str, task: str = "simplify") -> dict[str, Any]:
        """Evaluate a bounded mathematical AST; never eval/sympify model-controlled source."""
        if not isinstance(expression, str) or not expression.strip() or len(expression) > 300:
            return {"error": "Expression is empty or exceeds the 300-character limit."}
        if task not in {"simplify", "solve", "diff", "integrate", "factor"}:
            return {"error": "Unsupported symbolic operation."}

        def _run_safe_sympy() -> str:
            import sympy as sp  # type: ignore[import-untyped]

            symbols = {name: sp.Symbol(name) for name in ("x", "y", "z", "t")}
            constants = {"pi": sp.pi, "E": sp.E}
            functions = {
                "sqrt": sp.sqrt, "sin": sp.sin, "cos": sp.cos, "tan": sp.tan,
                "log": sp.log, "exp": sp.exp, "Abs": sp.Abs,
            }
            binary = {
                ast.Add: lambda a, b: a + b,
                ast.Sub: lambda a, b: a - b,
                ast.Mult: lambda a, b: a * b,
                ast.Div: lambda a, b: a / b,
                ast.Pow: lambda a, b: a**b,
            }
            unary = {ast.UAdd: lambda a: a, ast.USub: lambda a: -a}

            try:
                root = ast.parse(expression, mode="eval")
            except SyntaxError as exc:
                raise ValueError("Invalid mathematical expression.") from exc
            nodes = list(ast.walk(root))
            if len(nodes) > 80:
                raise ValueError("Expression is too complex.")

            def convert(node: ast.AST) -> Any:
                if isinstance(node, ast.Expression):
                    return convert(node.body)
                if isinstance(node, ast.Constant) and type(node.value) in (int, float):
                    if abs(node.value) > 10**9:
                        raise ValueError("Numeric literal is too large.")
                    return sp.Rational(str(node.value))
                if isinstance(node, ast.Name):
                    if node.id in symbols:
                        return symbols[node.id]
                    if node.id in constants:
                        return constants[node.id]
                    raise ValueError("Only x, y, z, t, pi and E are permitted.")
                if isinstance(node, ast.BinOp) and type(node.op) in binary:
                    left, right = convert(node.left), convert(node.right)
                    if isinstance(node.op, ast.Pow):
                        if not right.is_number or abs(float(right)) > 12:
                            raise ValueError(\n                                "Powers are limited to numeric exponents from -12 to 12."\n                            )
                    return binary[type(node.op)](left, right)
                if isinstance(node, ast.UnaryOp) and type(node.op) in unary:
                    return unary[type(node.op)](convert(node.operand))
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    fn = functions.get(node.func.id)
                    if fn is None or node.keywords or len(node.args) != 1:
                        raise ValueError(\n                            "Only approved single-argument math functions are allowed."\n                        )
                    return fn(convert(node.args[0]))
                raise ValueError("Unsupported syntax in mathematical expression.")

            expr = convert(root)
            x = symbols["x"]
            if task == "solve":
                if not expr.is_polynomial(x) or sp.degree(expr, x) > 6:
                    raise ValueError(\n                        "Equation solving is limited to polynomials of degree 6 or less."\n                    )
                result = sp.solve(expr, x)
            elif task == "diff":
                result = sp.diff(expr, x)
            elif task == "integrate":
                result = sp.integrate(expr, x)
            elif task == "factor":
                result = sp.factor(expr)
            else:
                result = sp.simplify(expr)
            return str(result)

        try:
            output = await asyncio.wait_for(asyncio.to_thread(_run_safe_sympy), timeout=3.0)
            return {"output": output}
        except TimeoutError:
            return {"error": "Symbolic calculation exceeded its time limit."}
        except ImportError:
            return {"error": "Symbolic verification is unavailable; do not guess the result."}
        except ValueError as exc:
            return {"error": str(exc)}
        except Exception:
            return {"error": "Symbolic verification failed; do not guess the result."}

    tools["solveSymbolicMath"] = ToolDefinition(
        name="solveSymbolicMath",
        description=(
            "Verify symbolic algebra, equations, derivatives, integrals, or factoring "
            "using Python/SymPy before presenting the final mathematical result."
        ),
        parameters={
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": (
                        "Mathematical expression in Python/SymPy syntax (e.g. 'x**2 - 5*x + 6')."
                    ),
                },
                "task": {
                    "type": "string",
                    "enum": ["simplify", "solve", "diff", "integrate", "factor"],
                    "description": "Operation to perform.",
                },
            },
            "required": ["expression"],
        },
        handler=_solve_symbolic_math,
    )

    async def _balance_chemical_equation(reactants: str, products: str) -> dict[str, Any]:
        def _run_local_balance() -> str | None:
            try:
                import sympy as sp  # type: ignore[import-untyped]

                def parse_formula(f: str) -> dict[str, int]:
                    tokens = re.findall(r"([A-Z][a-z]*)(\d*)", f)
                    counts: dict[str, int] = {}
                    for el, n in tokens:
                        counts[el] = counts.get(el, 0) + (int(n) if n else 1)
                    return counts

                r_list = [x.strip() for x in reactants.split("+") if x.strip()]
                p_list = [x.strip() for x in products.split("+") if x.strip()]
                r_parsed = [parse_formula(x) for x in r_list]
                p_parsed = [parse_formula(x) for x in p_list]
                elements = sorted({e for d in r_parsed + p_parsed for e in d})
                rows = [
                    [d.get(el, 0) for d in r_parsed] + [-d.get(el, 0) for d in p_parsed]
                    for el in elements
                ]
                ns = sp.Matrix(rows).nullspace()
                if not ns:
                    return "Could not balance equation"
                vec = ns[0]
                lcm = sp.ilcm(*[sp.fraction(v)[1] for v in vec])
                coeffs = [abs(int(v * lcm)) for v in vec]
                r_c = coeffs[: len(r_list)]
                p_c = coeffs[len(r_list) :]
                lhs = " + ".join(
                    (f"{c} " if c > 1 else "") + s for c, s in zip(r_c, r_list, strict=True)
                )
                rhs = " + ".join(
                    (f"{c} " if c > 1 else "") + s for c, s in zip(p_c, p_list, strict=True)
                )
                return f"{lhs} -> {rhs}"
            except ImportError:
                return None
            except Exception as exc:
                return f"Error: {exc}"

        local_out = await asyncio.to_thread(_run_local_balance)
        if local_out is not None:
            return {"output": local_out}

        script = (
            "try:\n"
            "    import re\n"
            "    import sympy as sp\n"
            "    def parse_formula(f):\n"
            "        tokens = re.findall(r'([A-Z][a-z]*)(\\d*)', f)\n"
            "        counts = {}\n"
            "        for el, n in tokens:\n"
            "            counts[el] = counts.get(el, 0) + (int(n) if n else 1)\n"
            "        return counts\n"
            f"    r_list = [x.strip() for x in {reactants!r}.split('+') if x.strip()]\n"
            f"    p_list = [x.strip() for x in {products!r}.split('+') if x.strip()]\n"
            "    r_parsed = [parse_formula(x) for x in r_list]\n"
            "    p_parsed = [parse_formula(x) for x in p_list]\n"
            "    elements = sorted({e for d in r_parsed + p_parsed for e in d})\n"
            "    rows = []\n"
            "    for el in elements:\n"
            "        r_row = [d.get(el, 0) for d in r_parsed]\n"
            "        p_row = [-d.get(el, 0) for d in p_parsed]\n"
            "        rows.append(r_row + p_row)\n"
            "    ns = sp.Matrix(rows).nullspace()\n"
            "    if not ns:\n"
            "        print('Could not balance equation')\n"
            "    else:\n"
            "        vec = ns[0]\n"
            "        lcm = sp.ilcm(*[sp.fraction(v)[1] for v in vec])\n"
            "        coeffs = [abs(int(v * lcm)) for v in vec]\n"
            "        r_c = coeffs[:len(r_list)]\n"
            "        p_c = coeffs[len(r_list):]\n"
            "        lhs = ' + '.join((f'{c} ' if c > 1 else '') + s for c, s in zip(r_c, r_list))\n"  # noqa: E501
            "        rhs = ' + '.join((f'{c} ' if c > 1 else '') + s for c, s in zip(p_c, p_list))\n"  # noqa: E501
            "        print(f'{lhs} -> {rhs}')\n"
            "except Exception as e:\n"
            "    print('Error:', e)\n"
        )
        output = await execute_code_sandboxed(script, language="python")
        return {"output": output or "Chemical equation balancing unavailable."}

    tools["balanceChemicalEquation"] = ToolDefinition(
        name="balanceChemicalEquation",
        description=(
            "Balance a chemical equation using stoichiometry matrix nullspace in Python/SymPy "
            "before presenting it to the student."
        ),
        parameters={
            "type": "object",
            "properties": {
                "reactants": {
                    "type": "string",
                    "description": "Plus-separated reactants (e.g. 'Fe + O2').",
                },
                "products": {
                    "type": "string",
                    "description": "Plus-separated products (e.g. 'Fe2O3').",
                },
            },
            "required": ["reactants", "products"],
        },
        handler=_balance_chemical_equation,
    )

    return tools
