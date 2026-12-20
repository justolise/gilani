/* eslint-disable prettier/prettier */
import React, { useMemo } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import Svg, { Circle, Line, Path, Polygon, Text as SvgText } from "react-native-svg";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";

type EducationalDiagramKind = "geometry" | "fbd" | "circuit";

interface PointSpec {
  name: string;
  coords: [number, number];
  label?: string;
  color?: string;
}

interface GeometrySpec {
  title?: string;
  boundingbox?: [number, number, number, number];
  axis?: boolean;
  points?: PointSpec[];
  segments?: [string, string][];
  polygons?: string[][];
  circles?: { center: string; through?: string; radius?: number; color?: string }[];
  angles?: { points: [string, string, string]; name?: string; radius?: number }[];
}

interface ForceSpec {
  label?: string;
  mag: number;
  angle: number;
  color?: string;
}

interface FbdSpec {
  title?: string;
  mass?: string | number;
  forces: ForceSpec[];
}

interface CircuitComponent {
  type: string;
  label?: string;
  value?: string;
}

interface CircuitSpec {
  title?: string;
  components?: CircuitComponent[];
}

interface EducationalDiagramCardProps {
  kind: EducationalDiagramKind;
  source: string;
}

const SIZE = 320;
const HEIGHT = 260;
const PADDING = 24;

function displayText(value: unknown, fallback = ""): string {
  return typeof value === "string" || typeof value === "number"
    ? String(value).slice(0, 100)
    : fallback;
}

function safeColor(value: unknown, fallback: string): string {
  return typeof value === "string" && /^#[0-9a-fA-F]{3,8}$/.test(value)
    ? value
    : fallback;
}

function parseJson<T>(source: string): T | null {
  try {
    return JSON.parse(source) as T;
  } catch {
    return null;
  }
}

function CardFrame({
  title,
  children,
  colors,
}: {
  title: string;
  children: React.ReactNode;
  colors: ThemeColors;
}) {
  return (
    <View
      style={{
        borderWidth: 1,
        borderColor: colors.border,
        borderRadius: 12,
        backgroundColor: colors.surface,
        overflow: "hidden",
        marginVertical: 6,
      }}
    >
      <View
        style={{
          paddingHorizontal: 12,
          paddingVertical: 8,
          borderBottomWidth: 1,
          borderBottomColor: colors.border,
          backgroundColor: colors.surfaceMuted,
        }}
      >
        <Text style={{ color: colors.textSecondary, fontSize: 11, fontWeight: "800" }}>
          {title}
        </Text>
      </View>
      <View style={{ padding: 10 }}>{children}</View>
    </View>
  );
}

function GeometryDiagram({ spec, colors }: { spec: GeometrySpec; colors: ThemeColors }) {
  const points = (Array.isArray(spec.points) ? spec.points : []).filter(
    (point) =>
      !!point &&
      typeof point === "object" &&
      typeof point.name === "string" &&
      Array.isArray(point.coords) &&
      point.coords.length === 2 &&
      point.coords.every((value) => Number.isFinite(value)),
  );
  const bounds =
    Array.isArray(spec.boundingbox) && spec.boundingbox.length === 4
      ? spec.boundingbox
      : [-6, 6, 6, -6];
  const [left, top, right, bottom] = bounds;
  const xMin = Number.isFinite(left) ? left : -6;
  const xMax = Number.isFinite(right) && right !== xMin ? right : 6;
  const yMax = Number.isFinite(top) ? top : 6;
  const yMin = Number.isFinite(bottom) && bottom !== yMax ? bottom : -6;
  const plotWidth = SIZE - PADDING * 2;
  const plotHeight = HEIGHT - PADDING * 2;
  const scaleX = plotWidth / (xMax - xMin);
  const scaleY = plotHeight / (yMax - yMin);
  const scale = Math.min(Math.abs(scaleX), Math.abs(scaleY));
  const toScreen = (x: number, y: number) => ({
    x: PADDING + ((x - xMin) / (xMax - xMin)) * plotWidth,
    y: PADDING + ((yMax - y) / (yMax - yMin)) * plotHeight,
  });
  const byName = new Map(points.map((point) => [point.name, point]));
  const pointPosition = (name: string) => {
    const point = byName.get(name);
    return point ? toScreen(point.coords[0], point.coords[1]) : null;
  };
  const axisColor = colors.textMuted;

  return (
    <Svg width="100%" height={HEIGHT} viewBox={`0 0 ${SIZE} ${HEIGHT}`}>
      {spec.axis !== false && xMin <= 0 && xMax >= 0 ? (
        <Line
          x1={toScreen(0, 0).x}
          y1={PADDING}
          x2={toScreen(0, 0).x}
          y2={HEIGHT - PADDING}
          stroke={axisColor}
          strokeWidth={1}
          strokeDasharray="3 4"
          opacity={0.7}
        />
      ) : null}
      {spec.axis !== false && yMin <= 0 && yMax >= 0 ? (
        <Line
          x1={PADDING}
          y1={toScreen(0, 0).y}
          x2={SIZE - PADDING}
          y2={toScreen(0, 0).y}
          stroke={axisColor}
          strokeWidth={1}
          strokeDasharray="3 4"
          opacity={0.7}
        />
      ) : null}
      {(Array.isArray(spec.polygons) ? spec.polygons : [])
        .filter((polygon) => Array.isArray(polygon))
        .slice(0, 20)
        .map((polygon, index) => {
        const coords = polygon.map(pointPosition).filter(Boolean) as { x: number; y: number }[];
        if (coords.length < 3) return null;
        return (
          <Polygon
            key={`poly-${index}`}
            points={coords.map((point) => `${point.x},${point.y}`).join(" ")}
            fill="#2563eb"
            fillOpacity={0.12}
            stroke="#2563eb"
            strokeWidth={2}
          />
        );
      })}
      {(Array.isArray(spec.segments) ? spec.segments : [])
        .filter((segment) => Array.isArray(segment) && segment.length === 2)
        .slice(0, 40)
        .map(([start, end], index) => {
        const a = pointPosition(start);
        const b = pointPosition(end);
        if (!a || !b) return null;
        return (
          <Line
            key={`segment-${index}`}
            x1={a.x}
            y1={a.y}
            x2={b.x}
            y2={b.y}
            stroke="#2563eb"
            strokeWidth={2}
          />
        );
      })}
      {(Array.isArray(spec.circles) ? spec.circles : [])
        .filter((circle) => !!circle && typeof circle === "object")
        .slice(0, 20)
        .map((circle, index) => {
        const center = pointPosition(circle.center);
        if (!center) return null;
        const through = circle.through ? pointPosition(circle.through) : null;
        const radius = through
          ? Math.hypot(through.x - center.x, through.y - center.y)
          : Math.max(
              2,
              Math.min(100, (Number.isFinite(circle.radius) ? Math.abs(circle.radius!) : 2) * scale),
            );
        return (
          <Circle
            key={`circle-${index}`}
            cx={center.x}
            cy={center.y}
            r={radius}
            fill="none"
            stroke={safeColor(circle.color, "#059669")}
            strokeWidth={2}
          />
        );
      })}
      {(Array.isArray(spec.angles) ? spec.angles : [])
        .filter(
          (angle) =>
            !!angle &&
            typeof angle === "object" &&
            Array.isArray(angle.points) &&
            angle.points.length === 3,
        )
        .slice(0, 20)
        .map((angle, index) => {
        const [firstName, vertexName, lastName] = angle.points;
        const first = pointPosition(firstName);
        const vertex = pointPosition(vertexName);
        const last = pointPosition(lastName);
        if (!first || !vertex || !last) return null;
        const start = Math.atan2(first.y - vertex.y, first.x - vertex.x);
        const end = Math.atan2(last.y - vertex.y, last.x - vertex.x);
        let delta = end - start;
        while (delta > Math.PI) delta -= Math.PI * 2;
        while (delta < -Math.PI) delta += Math.PI * 2;
        const radius = Math.max(
          8,
          Math.min(42, (Number.isFinite(angle.radius) ? Math.abs(angle.radius!) : 1) * scale),
        );
        const sx = vertex.x + Math.cos(start) * radius;
        const sy = vertex.y + Math.sin(start) * radius;
        const ex = vertex.x + Math.cos(start + delta) * radius;
        const ey = vertex.y + Math.sin(start + delta) * radius;
        return (
          <React.Fragment key={`angle-${index}`}>
            <Path
              d={`M ${sx} ${sy} A ${radius} ${radius} 0 ${Math.abs(delta) > Math.PI ? 1 : 0} ${delta >= 0 ? 1 : 0} ${ex} ${ey}`}
              fill="none"
              stroke={colors.primary}
              strokeWidth={1.5}
            />
            {angle.name ? (
              <SvgText
                x={vertex.x + 16}
                y={vertex.y - 12}
                fontSize={10}
                fill={colors.text}
              >
                {displayText(angle.name)}
              </SvgText>
            ) : null}
          </React.Fragment>
        );
      })}
      {points.map((point, index) => {
        const position = pointPosition(point.name);
        if (!position) return null;
        const color = safeColor(point.color, colors.primary);
        return (
          <React.Fragment key={`point-${index}`}>
            <Circle cx={position.x} cy={position.y} r={4} fill={color} />
            <SvgText
              x={position.x + 7}
              y={position.y - 7}
              fontSize={10}
              fontWeight="600"
              fill={colors.text}
            >
              {displayText(point.label || point.name)}
            </SvgText>
          </React.Fragment>
        );
      })}
    </Svg>
  );
}

function FreeBodyDiagram({ spec, colors }: { spec: FbdSpec; colors: ThemeColors }) {
  const forces = (Array.isArray(spec.forces) ? spec.forces : [])
    .filter(
      (force) =>
        !!force &&
        typeof force === "object" &&
        Number.isFinite(force.mag) &&
        Number.isFinite(force.angle),
    )
    .slice(0, 12);
  const center = SIZE / 2;
  const maxMagnitude = Math.max(1, ...forces.map((force) => Math.abs(force.mag)));
  const maxLength = SIZE / 2 - 48;

  return (
    <Svg width="100%" height={SIZE} viewBox={`0 0 ${SIZE} ${SIZE}`}>
      <Line
        x1={12}
        y1={center}
        x2={SIZE - 12}
        y2={center}
        stroke={colors.borderStrong}
        strokeDasharray="4 4"
      />
      <Line
        x1={center}
        y1={12}
        x2={center}
        y2={SIZE - 12}
        stroke={colors.borderStrong}
        strokeDasharray="4 4"
      />
      <Circle cx={center} cy={center} r={10} fill={colors.text} />
      {spec.mass !== undefined ? (
        <SvgText x={center + 14} y={center - 12} fontSize={11} fill={colors.text}>
          {displayText(spec.mass)}
        </SvgText>
      ) : null}
      {forces.map((force, index) => {
        const radians = (force.angle * Math.PI) / 180;
        const length = Math.max(28, (Math.abs(force.mag) / maxMagnitude) * maxLength);
        const endX = center + Math.cos(radians) * length;
        const endY = center - Math.sin(radians) * length;
        const color = safeColor(force.color, ["#b04203", "#2563eb", "#059669", "#7c3aed"][index % 4]);
        const head = 9;
        const a1 = radians + Math.PI * 0.82;
        const a2 = radians - Math.PI * 0.82;
        const arrowPoints = [
          [endX, endY],
          [endX + Math.cos(a1) * head, endY - Math.sin(a1) * head],
          [endX + Math.cos(a2) * head, endY - Math.sin(a2) * head],
        ]
          .map(([x, y]) => `${x},${y}`)
          .join(" ");
        return (
          <React.Fragment key={index}>
            <Line
              x1={center}
              y1={center}
              x2={endX}
              y2={endY}
              stroke={color}
              strokeWidth={2.5}
            />
            <Polygon points={arrowPoints} fill={color} />
            {force.label ? (
              <SvgText
                x={endX + Math.cos(radians) * 14}
                y={endY - Math.sin(radians) * 14}
                fontSize={11}
                fontWeight="600"
                fill={color}
                textAnchor="middle"
              >
                {displayText(force.label)}
              </SvgText>
            ) : null}
          </React.Fragment>
        );
      })}
    </Svg>
  );
}

function CircuitDiagram({ spec, colors }: { spec: CircuitSpec; colors: ThemeColors }) {
  const components = (Array.isArray(spec.components) ? spec.components : [])
    .filter((component): component is CircuitComponent => !!component && typeof component === "object")
    .slice(0, 24);
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false}>
      <View style={styles.circuitRow}>
        {components.map((component, index) => (
          <View key={index} style={[styles.circuitComponent, { borderColor: colors.border }]}>
            <Text style={[styles.circuitType, { color: colors.primary }]}>
              {displayText(component.type, "component").toUpperCase()}
            </Text>
            {component.label || component.value ? (
              <Text style={[styles.circuitValue, { color: colors.text }]}>
                {[component.label, component.value].filter(Boolean).map((v) => displayText(v)).join(" = ")}
              </Text>
            ) : null}
          </View>
        ))}
      </View>
    </ScrollView>
  );
}

export function EducationalDiagramCard({ kind, source }: EducationalDiagramCardProps) {
  const { colors } = useTheme();
  const geometry = useMemo(() => parseJson<GeometrySpec>(source), [source]);
  const fbd = useMemo(() => parseJson<FbdSpec>(source), [source]);
  const circuit = useMemo(() => parseJson<CircuitSpec>(source), [source]);

  if (kind === "geometry" && geometry && Array.isArray(geometry.points)) {
    return (
      <CardFrame title={displayText(geometry.title, "Geometric Diagram")} colors={colors}>
        <GeometryDiagram spec={geometry} colors={colors} />
      </CardFrame>
    );
  }
  if (kind === "fbd" && fbd && Array.isArray(fbd.forces)) {
    return (
      <CardFrame title={displayText(fbd.title, "Free Body Diagram")} colors={colors}>
        <FreeBodyDiagram spec={fbd} colors={colors} />
      </CardFrame>
    );
  }
  if (kind === "circuit" && circuit && Array.isArray(circuit.components) && circuit.components.length) {
    return (
      <CardFrame title={displayText(circuit.title, "Circuit Schematic")} colors={colors}>
        <CircuitDiagram spec={circuit} colors={colors} />
      </CardFrame>
    );
  }

  return (
    <View style={[styles.fallback, { backgroundColor: colors.surfaceMuted, borderColor: colors.border }]}>
      <Text style={[styles.fallbackTitle, { color: colors.textSecondary }]}>
        {kind === "geometry" ? "Geometry specification" : kind === "fbd" ? "Free body diagram" : "Circuit specification"}
      </Text>
      <Text selectable style={[styles.fallbackCode, { color: colors.text }]}>{source}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  circuitRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 8 },
  circuitComponent: {
    borderWidth: 1,
    borderRadius: 12,
    paddingHorizontal: 12,
    paddingVertical: 10,
    backgroundColor: "#f5f2ed",
    gap: 4,
    minWidth: 88,
  },
  circuitType: { fontSize: 11, fontWeight: "800" },
  circuitValue: { fontSize: 11, fontFamily: "monospace" },
  fallback: { borderWidth: 1, borderRadius: 10, padding: 12, marginVertical: 6, gap: 8 },
  fallbackTitle: { fontSize: 11, fontWeight: "800" },
  fallbackCode: { fontSize: 12, fontFamily: "monospace" },
});
