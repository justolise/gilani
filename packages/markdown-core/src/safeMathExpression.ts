/**
 * Small, safe arithmetic expression parser for educational function plots.
 * It evaluates an allow-listed grammar and never uses eval or Function().
 */

type MathEvaluator = (x: number) => number;

const FUNCTIONS: Record<string, (...args: number[]) => number> = {
  sin: (...args) => Math.sin(args[0]),
  cos: (...args) => Math.cos(args[0]),
  tan: (...args) => Math.tan(args[0]),
  asin: (...args) => Math.asin(args[0]),
  acos: (...args) => Math.acos(args[0]),
  atan: (...args) => Math.atan(args[0]),
  sinh: (...args) => Math.sinh(args[0]),
  cosh: (...args) => Math.cosh(args[0]),
  tanh: (...args) => Math.tanh(args[0]),
  sqrt: (...args) => Math.sqrt(args[0]),
  abs: (...args) => Math.abs(args[0]),
  exp: (...args) => Math.exp(args[0]),
  ln: (...args) => Math.log(args[0]),
  log: (...args) => Math.log10(args[0]),
  log10: (...args) => Math.log10(args[0]),
  log2: (...args) => Math.log2(args[0]),
  floor: (...args) => Math.floor(args[0]),
  ceil: (...args) => Math.ceil(args[0]),
  round: (...args) => Math.round(args[0]),
  min: (...args) => Math.min(...args),
  max: (...args) => Math.max(...args),
  pow: (...args) => Math.pow(args[0], args[1]),
  sign: (...args) => Math.sign(args[0]),
};

type Token = { kind: "number" | "identifier" | "operator"; value: string };

function tokenize(source: string): Token[] | null {
  const input = source.trim();
  if (!input || input.length > 200) return null;
  const tokens: Token[] = [];
  const pattern =
    /\s*(?:(\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?|([A-Za-z_][A-Za-z0-9_]*)|([+\-*/%^(),]))/giy;
  let position = 0;

  while (position < input.length) {
    pattern.lastIndex = position;
    const match = pattern.exec(input);
    if (!match) return null;
    const value = match[0].trim();
    if (match[1]) {
      tokens.push({ kind: "number", value });
    } else if (match[2]) {
      tokens.push({ kind: "identifier", value: match[2].toLowerCase() });
    } else {
      tokens.push({ kind: "operator", value: match[3] ?? "" });
    }
    position = pattern.lastIndex;
    if (tokens.length > 256) return null;
  }
  return tokens;
}

export function compileMathExpression(source: string): MathEvaluator | null {
  const tokens = tokenize(source);
  if (!tokens) return null;
  let cursor = 0;

  const peek = () => tokens[cursor]?.value;
  const consume = (expected?: string): boolean => {
    if (expected !== undefined && peek() !== expected) return false;
    cursor += 1;
    return true;
  };

  const parseExpression = (): MathEvaluator | null => {
    const initial = parseTerm();
    if (!initial) return null;
    let left: MathEvaluator = initial;
    while (peek() === "+" || peek() === "-") {
      const operator = peek();
      consume();
      const right = parseTerm();
      if (!right) return null;
      const previous: MathEvaluator = left;
      left = (x: number): number =>
        operator === "+" ? previous(x) + right(x) : previous(x) - right(x);
    }
    return left;
  };

  const parseTerm = (): MathEvaluator | null => {
    const initial = parseUnary();
    if (!initial) return null;
    let left: MathEvaluator = initial;
    while (peek() === "*" || peek() === "/" || peek() === "%") {
      const operator = peek();
      consume();
      const right = parseUnary();
      if (!right) return null;
      const previous: MathEvaluator = left;
      left = (x: number): number => {
        const a: number = previous(x);
        const b: number = right(x);
        if (operator === "*") return a * b;
        if (operator === "/") return b === 0 ? Number.NaN : a / b;
        return b === 0 ? Number.NaN : a % b;
      };
    }
    return left;
  };

  const parseUnary = (): MathEvaluator | null => {
    if (peek() === "+") {
      consume("+");
      return parseUnary();
    }
    if (peek() === "-") {
      consume("-");
      const value = parseUnary();
      return value ? (x) => -value(x) : null;
    }
    return parsePower();
  };

  const parsePower = (): MathEvaluator | null => {
    const base = parsePrimary();
    if (!base) return null;
    if (peek() !== "^") return base;
    consume("^");
    const exponent = parseUnary();
    return exponent ? (x) => Math.pow(base(x), exponent(x)) : null;
  };

  const parsePrimary = (): MathEvaluator | null => {
    const token = tokens[cursor];
    if (!token) return null;

    if (token.kind === "number") {
      consume();
      const number = Number(token.value);
      return Number.isFinite(number) ? () => number : null;
    }

    if (token.value === "(") {
      consume("(");
      const nested = parseExpression();
      if (!nested || !consume(")")) return null;
      return nested;
    }

    if (token.kind !== "identifier") return null;
    consume();
    if (token.value === "x") return (x) => x;
    if (token.value === "pi") return () => Math.PI;
    if (token.value === "e") return () => Math.E;

    const fn = FUNCTIONS[token.value];
    if (!fn || !consume("(")) return null;
    const args: MathEvaluator[] = [];
    const first = parseExpression();
    if (!first) return null;
    args.push(first);
    while (consume(",")) {
      const next = parseExpression();
      if (!next) return null;
      args.push(next);
    }
    if (!consume(")")) return null;
    const validArity =
      token.value === "min" || token.value === "max"
        ? args.length >= 1
        : token.value === "pow"
          ? args.length === 2
          : args.length === 1;
    if (!validArity) return null;
    return (x) => fn(...args.map((argument) => argument(x)));
  };

  const result = parseExpression();
  if (!result || cursor !== tokens.length) return null;
  return (x) => {
    const value = result(x);
    return Number.isFinite(value) ? value : Number.NaN;
  };
}
