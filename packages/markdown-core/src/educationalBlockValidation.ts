/**
 * Validation contract for structured educational visual blocks.
 *
 * These checks are deliberately structural: they prevent malformed payloads
 * from reaching a renderer, but do not claim to prove scientific correctness.
 */

type ValidationResult = { valid: true } | { valid: false; reason: string };

type JsonObject = Record<string, unknown>;

const invalid = (reason: string): ValidationResult => ({ valid: false, reason });
const valid: ValidationResult = { valid: true };

function isObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function isPairOfNumbers(value: unknown): value is [number, number] {
  return Array.isArray(value) && value.length === 2 && value.every(isFiniteNumber);
}

function parseObject(source: string): JsonObject | null {
  try {
    const parsed: unknown = JSON.parse(source);
    return isObject(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

function validateFunctionPlot(source: string): ValidationResult {
  if (source.length > 32_000) return invalid("The graph specification is too large.");
  const spec = parseObject(source);

  // The graph renderer also supports a single, plain mathematical expression.
  if (!spec) {
    return source.trim() && source.length <= 200
      ? valid
      : invalid("Provide a valid graph expression or JSON graph specification.");
  }

  const functions = Array.isArray(spec.functions)
    ? spec.functions
    : Array.isArray(spec.data)
      ? spec.data
      : typeof spec.expr === "string"
        ? [{ expr: spec.expr }]
        : null;

  if (!functions || functions.length === 0 || functions.length > 12) {
    return invalid("A graph needs between 1 and 12 function expressions.");
  }

  for (const entry of functions) {
    if (!isObject(entry)) return invalid("Each graph function must be an object.");
    const expression = entry.expr ?? entry.fn;
    const hasExpression = typeof expression === "string" && expression.trim().length > 0;
    const hasPoints =
      Array.isArray(entry.points) &&
      entry.points.length > 0 &&
      entry.points.length <= 500 &&
      entry.points.every(isPairOfNumbers);

    if (
      (!hasExpression && !hasPoints) ||
      (hasExpression && (expression as string).length > 200) ||
      (entry.label !== undefined && typeof entry.label !== "string") ||
      (entry.color !== undefined && typeof entry.color !== "string")
    ) {
      return invalid(
        "Each graph series needs a supported expression or numeric [x, y] points, with optional label/color.",
      );
    }
  }

  const xDomain = isObject(spec.xAxis) ? spec.xAxis.domain : undefined;
  const yDomain = isObject(spec.yAxis) ? spec.yAxis.domain : undefined;
  if (
    (xDomain !== undefined && !isPairOfNumbers(xDomain)) ||
    (yDomain !== undefined && !isPairOfNumbers(yDomain))
  ) {
    return invalid("Graph axis domains must each contain two finite numbers.");
  }
  const xMin = spec.xMin ?? (isPairOfNumbers(xDomain) ? xDomain[0] : -10);
  const xMax = spec.xMax ?? (isPairOfNumbers(xDomain) ? xDomain[1] : 10);
  const yMin = spec.yMin ?? (isPairOfNumbers(yDomain) ? yDomain[0] : -10);
  const yMax = spec.yMax ?? (isPairOfNumbers(yDomain) ? yDomain[1] : 10);

  if (![xMin, xMax, yMin, yMax].every(isFiniteNumber)) {
    return invalid("Graph axis bounds must be finite numbers.");
  }
  const [xMinValue, xMaxValue, yMinValue, yMaxValue] = [xMin, xMax, yMin, yMax] as number[];
  if (xMinValue >= xMaxValue || yMinValue >= yMaxValue) {
    return invalid("Graph axis minimums must be below their maximums.");
  }

  if (Array.isArray(spec.points)) {
    if (spec.points.length > 200) return invalid("A graph may contain at most 200 plotted points.");
    if (
      !spec.points.every(
        (point) =>
          isObject(point) &&
          isFiniteNumber(point.x) &&
          isFiniteNumber(point.y) &&
          (point.label === undefined || typeof point.label === "string"),
      )
    ) {
      return invalid("Every plotted point needs finite numeric x and y coordinates.");
    }
  }
  return valid;
}

function validateGeometry(source: string): ValidationResult {
  if (source.length > 32_000) return invalid("The geometry specification is too large.");
  const spec = parseObject(source);
  if (!spec) return invalid("Geometry must be supplied as a JSON object.");

  const points = spec.points === undefined ? [] : spec.points;
  const segments = spec.segments === undefined ? [] : spec.segments;
  const polygons = spec.polygons === undefined ? [] : spec.polygons;
  const circles = spec.circles === undefined ? [] : spec.circles;
  const angles = spec.angles === undefined ? [] : spec.angles;

  if (
    !Array.isArray(points) ||
    !Array.isArray(segments) ||
    !Array.isArray(polygons) ||
    !Array.isArray(circles) ||
    !Array.isArray(angles)
  ) {
    return invalid("Geometry points, segments, polygons, circles and angles must be arrays.");
  }
  if (
    points.length > 100 ||
    segments.length > 200 ||
    polygons.length > 100 ||
    circles.length > 100 ||
    angles.length > 100
  ) {
    return invalid("The geometry specification contains too many objects.");
  }

  const names = new Set<string>();
  for (const point of points) {
    if (
      !isObject(point) ||
      typeof point.name !== "string" ||
      !point.name.trim() ||
      !isPairOfNumbers(point.coords) ||
      names.has(point.name) ||
      (point.label !== undefined && typeof point.label !== "string") ||
      (point.color !== undefined && typeof point.color !== "string")
    ) {
      return invalid("Every geometry point needs a unique name and two finite coordinates.");
    }
    names.add(point.name);
  }

  if (spec.boundingbox !== undefined) {
    const box = spec.boundingbox;
    if (
      !Array.isArray(box) ||
      box.length !== 4 ||
      !box.every(isFiniteNumber) ||
      box[0] >= box[2] ||
      box[1] <= box[3]
    ) {
      return invalid("The geometry bounding box must be [left, top, right, bottom].");
    }
  }

  const hasPoints = (refs: unknown[]) =>
    refs.every((name) => typeof name === "string" && names.has(name));
  for (const segment of segments) {
    if (!Array.isArray(segment) || segment.length !== 2 || !hasPoints(segment)) {
      return invalid("Every geometry segment must reference two defined points.");
    }
  }
  for (const polygon of polygons) {
    if (!Array.isArray(polygon) || polygon.length < 3 || !hasPoints(polygon)) {
      return invalid("Every geometry polygon must reference at least three defined points.");
    }
  }
  for (const circle of circles) {
    if (
      !isObject(circle) ||
      typeof circle.center !== "string" ||
      !names.has(circle.center) ||
      (circle.through !== undefined &&
        (typeof circle.through !== "string" || !names.has(circle.through))) ||
      (circle.radius !== undefined && (!isFiniteNumber(circle.radius) || circle.radius <= 0))
    ) {
      return invalid(
        "Every geometry circle needs a defined centre and a valid radius or through-point.",
      );
    }
  }
  for (const angle of angles) {
    if (
      !isObject(angle) ||
      !Array.isArray(angle.points) ||
      angle.points.length !== 3 ||
      !hasPoints(angle.points) ||
      (angle.radius !== undefined && (!isFiniteNumber(angle.radius) || angle.radius <= 0))
    ) {
      return invalid("Every geometry angle must reference three defined points.");
    }
  }
  return valid;
}

function validateFreeBodyDiagram(source: string): ValidationResult {
  if (source.length > 16_000) return invalid("The free-body diagram is too large.");
  const spec = parseObject(source);
  if (!spec || !Array.isArray(spec.forces) || spec.forces.length === 0 || spec.forces.length > 16) {
    return invalid("A free-body diagram needs between 1 and 16 force vectors.");
  }
  if (
    !spec.forces.every(
      (force) =>
        isObject(force) &&
        isFiniteNumber(force.mag) &&
        force.mag >= 0 &&
        isFiniteNumber(force.angle) &&
        (force.label === undefined || typeof force.label === "string") &&
        (force.color === undefined || typeof force.color === "string"),
    )
  ) {
    return invalid("Each force needs a finite magnitude and angle.");
  }
  return valid;
}

function validateCircuit(source: string): ValidationResult {
  if (source.length > 16_000) return invalid("The circuit specification is too large.");
  const spec = parseObject(source);
  if (
    !spec ||
    !Array.isArray(spec.components) ||
    spec.components.length === 0 ||
    spec.components.length > 32
  ) {
    return invalid("A circuit needs between 1 and 32 components.");
  }
  if (
    !spec.components.every(
      (component) =>
        isObject(component) &&
        typeof component.type === "string" &&
        component.type.trim().length > 0 &&
        (component.label === undefined || typeof component.label === "string") &&
        (component.value === undefined || typeof component.value === "string"),
    )
  ) {
    return invalid("Each circuit component needs a type and optional text label/value.");
  }
  return valid;
}

function validateSvg(source: string): ValidationResult {
  if (source.length > 100_000) return invalid("The SVG illustration is too large.");
  if (!/<svg(?:\s|>)/i.test(source) || !/<\/svg\s*>/i.test(source)) {
    return invalid("The illustration must contain a complete SVG element.");
  }
  return valid;
}

const validators: Record<string, (source: string) => ValidationResult> = {
  "function-plot": validateFunctionPlot,
  plot: validateFunctionPlot,
  "maths:graph": validateFunctionPlot,
  graph: validateFunctionPlot,
  geometry: validateGeometry,
  "maths:geometry": validateGeometry,
  fbd: validateFreeBodyDiagram,
  "physics:fbd": validateFreeBodyDiagram,
  circuit: validateCircuit,
  "physics:circuit": validateCircuit,
  svg: validateSvg,
  diagram: validateSvg,
};

export function validateEducationalBlock(language: string, source: string): ValidationResult {
  const validator = validators[language.toLowerCase()];
  return validator ? validator(source.trim()) : valid;
}
