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
from api.ai.tools.grounding import (
    execute_code_sandboxed,
    execute_web_search,
    search_wikipedia,
)
from api.core.config import settings
from api.services.knowledge_service import KnowledgeService


def build_tutor_tools(
    *,
    user_id: uuid.UUID,
    knowledge_svc: KnowledgeService,
    has_notes: bool = True,
    curriculum: str | None = None,
    subject: str | None = None,
    level: str | None = None,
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
                    curriculum=curriculum,
                    subject=subject,
                    level=level,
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

    if settings.e2b_api_key.strip() or settings.judge0_api_key.strip():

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
                "sqrt": sp.sqrt,
                "sin": sp.sin,
                "cos": sp.cos,
                "tan": sp.tan,
                "log": sp.log,
                "exp": sp.exp,
                "Abs": sp.Abs,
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
                if (
                    isinstance(node, ast.Constant)
                    and isinstance(node.value, (int, float))
                    and not isinstance(node.value, bool)
                ):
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
                    op_fn = binary[type(node.op)]
                    left, right = convert(node.left), convert(node.right)
                    if isinstance(node.op, ast.Pow):
                        if not right.is_number or abs(float(right)) > 12:
                            raise ValueError(
                                "Powers are limited to numeric exponents from -12 to 12."
                            )
                    return op_fn(left, right)
                if isinstance(node, ast.UnaryOp) and type(node.op) in unary:
                    return unary[type(node.op)](convert(node.operand))
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    fn = functions.get(node.func.id)
                    if fn is None or node.keywords or len(node.args) != 1:
                        raise ValueError(
                            "Only approved single-argument math functions are allowed."
                        )
                    return fn(convert(node.args[0]))
                raise ValueError("Unsupported syntax in mathematical expression.")

            expr = convert(root)
            x = symbols["x"]
            if task == "solve":
                if not expr.is_polynomial(x):
                    raise ValueError("Equation solving is limited to polynomials.")
                polynomial = sp.Poly(expr, x)
                if polynomial.degree() > 6:
                    raise ValueError(
                        "Equation solving is limited to polynomials of degree 6 or less."
                    )
                result = sp.solve(polynomial.as_expr(), x)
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
        """Balance grouped formulae, hydrates, and ions with explicit caret charges."""

        def _run_local_balance() -> str:
            import sympy as sp  # type: ignore[import-untyped]

            elements_allowed = set(
                (
                    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe "
                    "Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In "
                    "Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Ho Er Tm Yb Lu Hf "
                    "Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am "
                    "Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og"
                ).split()
            )

            def parse_formula(formula: str) -> tuple[dict[str, int], int]:
                if not formula or len(formula) > 100:
                    raise ValueError("Each chemical formula must contain 1-100 characters.")

                # Explicit charge notation avoids ambiguity with ordinary subscripts:
                # Fe^3+, SO4^2-, and e^- are supported.
                charge = 0
                electron_match = re.fullmatch(r"e\^(\d*)([+-])", formula)
                if electron_match:
                    magnitude = int(electron_match.group(1) or "1")
                    if magnitude < 1 or magnitude > 1000:
                        raise ValueError("Ion charges must be between 1 and 1000.")
                    return {}, magnitude if electron_match.group(2) == "+" else -magnitude

                charge_match = re.search(r"\^(\d*)([+-])$", formula)
                if charge_match:
                    magnitude = int(charge_match.group(1) or "1")
                    if magnitude < 1 or magnitude > 1000:
                        raise ValueError("Ion charges must be between 1 and 1000.")
                    charge = magnitude if charge_match.group(2) == "+" else -magnitude
                    formula = formula[: charge_match.start()]
                if not formula or "^" in formula or "+" in formula or "-" in formula:
                    raise ValueError(f"Invalid chemical formula: {formula}")

                def parse_component(component: str) -> dict[str, int]:
                    tokens = re.findall(r"[A-Z][a-z]?|[()\[\]]|\d+", component)
                    if not tokens or "".join(tokens) != component:
                        raise ValueError(f"Invalid chemical formula: {component}")

                    index = 0

                    def read_multiplier() -> int:
                        nonlocal index
                        if index < len(tokens) and tokens[index].isdigit():
                            value = int(tokens[index])
                            index += 1
                            if value < 1 or value > 1000:
                                raise ValueError("Formula subscripts must be between 1 and 1000.")
                            return value
                        return 1

                    def parse_group(closing: str | None = None, depth: int = 0) -> dict[str, int]:
                        nonlocal index
                        if depth > 20:
                            raise ValueError("Chemical formula nesting is too deep.")
                        group: dict[str, int] = {}
                        while index < len(tokens):
                            token = tokens[index]
                            if token in (")", "]"):
                                if token != closing:
                                    raise ValueError(f"Unmatched bracket in formula: {component}")
                                index += 1
                                if not group:
                                    raise ValueError(
                                        "Empty groups are not valid in chemical formulae."
                                    )
                                return group
                            if token in ("(", "["):
                                expected = ")" if token == "(" else "]"
                                index += 1
                                nested = parse_group(expected, depth + 1)
                                multiplier = read_multiplier()
                                for element, amount in nested.items():
                                    group[element] = group.get(element, 0) + amount * multiplier
                                continue
                            if token[0].isupper():
                                if token not in elements_allowed:
                                    raise ValueError(f"Unknown chemical element: {token}")
                                index += 1
                                group[token] = group.get(token, 0) + read_multiplier()
                                continue
                            raise ValueError(f"Unexpected token in chemical formula: {token}")
                        if closing:
                            raise ValueError(f"Unclosed bracket in formula: {component}")
                        if not group:
                            raise ValueError(f"Invalid chemical formula: {component}")
                        return group

                    parsed = parse_group()
                    if index != len(tokens):
                        raise ValueError(f"Unexpected trailing token in formula: {component}")
                    return parsed

                totals: dict[str, int] = {}
                # Hydrates use either the middle dot (·) or a plain period.
                for component in re.split(r"[·.]", formula):
                    if not component:
                        raise ValueError(f"Invalid hydrate notation: {formula}")
                    leading_match = re.match(r"(\d+)(?=[A-Z(\[])", component)
                    component_multiplier = int(leading_match.group(1)) if leading_match else 1
                    if component_multiplier < 1 or component_multiplier > 1000:
                        raise ValueError("Formula coefficients must be between 1 and 1000.")
                    if leading_match:
                        component = component[leading_match.end() :]
                    parsed_component = parse_component(component)
                    for element, amount in parsed_component.items():
                        totals[element] = totals.get(element, 0) + amount * component_multiplier
                if not totals and charge == 0:
                    raise ValueError(f"Invalid chemical formula: {formula}")
                return totals, charge

            def split_side(side: str) -> list[str]:
                terms = [term.strip() for term in re.split(r"\s+\+\s+", side.strip())]
                if not side.strip() or any(not term for term in terms) or len(terms) > 10:
                    raise ValueError("Provide 1-10 valid compounds on each side of the equation.")
                return terms

            reactant_list = split_side(reactants)
            product_list = split_side(products)
            parsed = [parse_formula(item) for item in reactant_list + product_list]
            element_counts = [formula for formula, _charge in parsed]
            charges = [charge for _formula, charge in parsed]
            elements = sorted({element for formula in element_counts for element in formula})
            rows = [
                [formula.get(element, 0) for formula in element_counts[: len(reactant_list)]]
                + [-formula.get(element, 0) for formula in element_counts[len(reactant_list) :]]
                for element in elements
            ]
            if any(charges):
                rows.append(
                    charges[: len(reactant_list)]
                    + [-charge for charge in charges[len(reactant_list) :]]
                )
            nullspace = sp.Matrix(rows).nullspace()
            if not nullspace:
                return "Could not balance equation; check that the compounds are correct."

            vector = nullspace[0]
            common_denominator = sp.ilcm(*(sp.denom(value) for value in vector))
            coefficients = [int(value * common_denominator) for value in vector]
            if all(value < 0 for value in coefficients):
                coefficients = [-value for value in coefficients]
            if any(value <= 0 for value in coefficients):
                return "Could not find positive coefficients for this equation."

            divisor = sp.igcd(*coefficients)
            coefficients = [value // divisor for value in coefficients]
            for row in rows:
                conserved = sum(
                    value * coefficient
                    for value, coefficient in zip(row, coefficients, strict=True)
                )
                if conserved != 0:
                    return "Could not verify atom conservation for this equation."

            left_coefficients = coefficients[: len(reactant_list)]
            right_coefficients = coefficients[len(reactant_list) :]
            lhs = " + ".join(
                (f"{coefficient} " if coefficient > 1 else "") + formula
                for coefficient, formula in zip(left_coefficients, reactant_list, strict=True)
            )
            rhs = " + ".join(
                (f"{coefficient} " if coefficient > 1 else "") + formula
                for coefficient, formula in zip(right_coefficients, product_list, strict=True)
            )
            return f"{lhs} -> {rhs}"

        try:
            output = await asyncio.wait_for(asyncio.to_thread(_run_local_balance), timeout=3.0)
            return {"output": output}
        except TimeoutError:
            return {"error": "Chemical equation balancing exceeded its time limit."}
        except ImportError:
            return {"error": "Chemical equation balancing is unavailable; do not guess the result."}
        except ValueError as exc:
            return {"error": str(exc)}
        except Exception:
            return {"error": "Chemical equation balancing failed; do not guess the result."}

    tools["balanceChemicalEquation"] = ToolDefinition(
        name="balanceChemicalEquation",
        description=(
            "Balance chemical equations using a verified stoichiometry matrix nullspace. Supports "
            "nested groups, hydrates (· or .), and explicit caret charges such as Fe^3+, SO4^2-, "
            "and e^-; do not omit charge conservation."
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

    async def _search_wikipedia(topic: str) -> dict[str, Any]:
        text, sources = await search_wikipedia(topic)
        return {
            "content": text or "No Wikipedia summary found for this topic.",
            "sources": sources,
        }

    tools["searchWikipedia"] = ToolDefinition(
        name="searchWikipedia",
        description=(
            "Look up verified encyclopedia summaries for historical events, scientific terms, "
            "biographies, geography, or biology/chemistry definitions."
        ),
        parameters={
            "type": "object",
            "properties": {
                "topic": {
                    "type": "string",
                    "description": "Topic or entity name to look up (e.g. 'Haber process').",
                },
            },
            "required": ["topic"],
        },
        handler=_search_wikipedia,
    )

    unit_factors: dict[str, tuple[str, float, float]] = {
        # (dimension, scale_to_base, offset)
        "m": ("length", 1.0, 0.0),
        "cm": ("length", 0.01, 0.0),
        "mm": ("length", 0.001, 0.0),
        "km": ("length", 1000.0, 0.0),
        "kg": ("mass", 1.0, 0.0),
        "g": ("mass", 0.001, 0.0),
        "mg": ("mass", 1e-6, 0.0),
        "s": ("time", 1.0, 0.0),
        "min": ("time", 60.0, 0.0),
        "h": ("time", 3600.0, 0.0),
        "l": ("volume", 0.001, 0.0),
        "dm3": ("volume", 0.001, 0.0),
        "ml": ("volume", 1e-6, 0.0),
        "cm3": ("volume", 1e-6, 0.0),
        "m3": ("volume", 1.0, 0.0),
        "m/s": ("speed", 1.0, 0.0),
        "km/h": ("speed", 1.0 / 3.6, 0.0),
        "pa": ("pressure", 1.0, 0.0),
        "kpa": ("pressure", 1000.0, 0.0),
        "atm": ("pressure", 101325.0, 0.0),
        "j": ("energy", 1.0, 0.0),
        "kj": ("energy", 1000.0, 0.0),
        "ev": ("energy", 1.602176634e-19, 0.0),
        "k": ("temp", 1.0, 0.0),
        "c": ("temp", 1.0, 273.15),
    }

    async def _convert_units(value: float, from_unit: str, to_unit: str) -> dict[str, Any]:
        try:
            import pint  # type: ignore[import-untyped]

            ureg = pint.UnitRegistry()

            def _norm_unit(u: str) -> str:
                cleaned = u.strip().replace("°C", "degC").replace("°F", "degF").replace("³", "^3")
                return re.sub(r"\b(mm|cm|dm|km|m)([23])\b", r"\1^\2", cleaned)

            src_u = _norm_unit(from_unit)
            dst_u = _norm_unit(to_unit)
            qty = ureg.Quantity(value, src_u).to(dst_u)
            return {
                "value": value,
                "from": from_unit,
                "to": to_unit,
                "result": round(float(qty.magnitude), 8),
            }
        except ImportError:
            pass
        except Exception as exc:
            return {"error": f"Unit conversion failed: {exc}"}

        src_key = from_unit.strip().lower().replace("³", "3").replace("°", "")
        dst_key = to_unit.strip().lower().replace("³", "3").replace("°", "")
        src = unit_factors.get(src_key)
        dst = unit_factors.get(dst_key)
        if not src or not dst:
            return {"error": f"Unsupported unit conversion: {from_unit} -> {to_unit}"}
        if src[0] != dst[0]:
            return {
                "error": f"Incompatible dimensions: {from_unit} ({src[0]}) vs {to_unit} ({dst[0]})"
            }
        base_val = value * src[1] + src[2]
        converted = (base_val - dst[2]) / dst[1]
        return {"value": value, "from": from_unit, "to": to_unit, "result": round(converted, 8)}

    tools["convertUnits"] = ToolDefinition(
        name="convertUnits",
        description=(
            "Deterministically convert physical quantities and compound SI/derived units "
            "(e.g. cm3->dm3, km/h->m/s, kg/m^3->g/cm^3, kWh->MJ, degC->K) using Pint."
        ),
        parameters={
            "type": "object",
            "properties": {
                "value": {"type": "number", "description": "Numeric quantity to convert."},
                "from_unit": {"type": "string", "description": "Source unit (e.g. 'cm3')."},
                "to_unit": {"type": "string", "description": "Target unit (e.g. 'dm3')."},
            },
            "required": ["value", "from_unit", "to_unit"],
        },
        handler=_convert_units,
    )

    async def _compute_numerical(
        operation: str,
        values: list[float],
    ) -> dict[str, Any]:
        if not values or len(values) > 500:
            return {"error": "Provide between 1 and 500 numeric values."}
        try:
            import numpy as np

            arr = np.asarray(values, dtype=float)
            op = operation.strip().lower()
            if op == "mean":
                res = float(np.mean(arr))
            elif op == "median":
                res = float(np.median(arr))
            elif op == "std":
                res = float(np.std(arr, ddof=1 if len(arr) > 1 else 0))
            elif op == "sum":
                res = float(np.sum(arr))
            elif op == "min_max":
                return {"min": float(np.min(arr)), "max": float(np.max(arr))}
            else:
                return {"error": f"Unsupported operation: {operation}"}
            return {"operation": op, "count": len(values), "result": round(res, 8)}
        except Exception as exc:
            return {"error": f"Numerical computation failed: {exc}"}

    tools["computeNumerical"] = ToolDefinition(
        name="computeNumerical",
        description=(
            "Run deterministic NumPy descriptive statistics (mean, median, std, sum, min_max) "
            "for Mathematics, Economics, Geography, and Science datasets."
        ),
        parameters={
            "type": "object",
            "properties": {
                "operation": {
                    "type": "string",
                    "enum": ["mean", "median", "std", "sum", "min_max"],
                    "description": "Statistical operation to compute.",
                },
                "values": {
                    "type": "array",
                    "items": {"type": "number"},
                    "description": "List of numeric values.",
                },
            },
            "required": ["operation", "values"],
        },
        handler=_compute_numerical,
    )

    return tools
