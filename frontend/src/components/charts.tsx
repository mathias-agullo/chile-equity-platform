import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ReactNode } from "react";

export interface ChartSeries {
  key: string;
  label: string;
  color?: string;
  kind?: "line" | "bar" | "area";
  dashed?: boolean;
  yAxis?: "left" | "right";
}

const PALETTE = ["var(--ink)", "var(--action)", "var(--ink-soft)", "var(--positive)", "var(--negative)", "var(--launch)"];

function TooltipCard({
  active,
  payload,
  label,
  format,
}: {
  active?: boolean;
  payload?: { name?: string; value?: number; color?: string; dataKey?: string }[];
  label?: string | number;
  format?: (value: number, key: string) => string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="chart-tooltip">
      <strong>{label}</strong>
      {payload.map((item, index) => (
        <div className="row" key={index} style={{ color: item.color }}>
          <span>{item.name}</span>
          <span>
            {item.value === null || item.value === undefined
              ? "—"
              : format
                ? format(item.value, String(item.dataKey))
                : new Intl.NumberFormat("es-CL", { maximumFractionDigits: 2 }).format(item.value)}
          </span>
        </div>
      ))}
    </div>
  );
}

export function TimeSeriesChart({
  data,
  xKey = "date",
  series,
  height = 280,
  format,
  yFormat,
  rightFormat,
  legend = true,
  tickFormatter,
}: {
  data: Record<string, string | number | null>[];
  xKey?: string;
  series: ChartSeries[];
  height?: number;
  format?: (value: number, key: string) => string;
  yFormat?: (value: number) => string;
  rightFormat?: (value: number) => string;
  legend?: boolean;
  tickFormatter?: (value: string) => string;
}) {
  const hasRight = series.some((s) => s.yAxis === "right");
  return (
    <div className="chart-box" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 8, right: hasRight ? 8 : 12, bottom: 4, left: 4 }}>
          <CartesianGrid stroke="var(--hair)" strokeDasharray="2 3" vertical={false} />
          <XAxis
            dataKey={xKey}
            tickLine={false}
            axisLine={{ stroke: "var(--hair)" }}
            minTickGap={28}
            tickFormatter={tickFormatter}
          />
          <YAxis
            yAxisId="left"
            tickLine={false}
            axisLine={false}
            width={62}
            tickFormatter={yFormat}
          />
          {hasRight && (
            <YAxis
              yAxisId="right"
              orientation="right"
              tickLine={false}
              axisLine={false}
              width={54}
              tickFormatter={rightFormat}
            />
          )}
          <Tooltip content={<TooltipCard format={format} />} />
          {legend && <Legend iconType="plainline" wrapperStyle={{ fontSize: 11 }} />}
          {series.map((item, index) => {
            const color = item.color ?? PALETTE[index % PALETTE.length];
            const axis = item.yAxis ?? "left";
            if (item.kind === "bar") {
              return (
                <Bar
                  key={item.key}
                  dataKey={item.key}
                  name={item.label}
                  fill={color}
                  yAxisId={axis}
                  radius={[2, 2, 0, 0]}
                  maxBarSize={26}
                />
              );
            }
            if (item.kind === "area") {
              return (
                <Area
                  key={item.key}
                  type="monotone"
                  dataKey={item.key}
                  name={item.label}
                  stroke={color}
                  fill={color}
                  fillOpacity={0.1}
                  strokeWidth={1.6}
                  yAxisId={axis}
                  dot={false}
                />
              );
            }
            return (
              <Line
                key={item.key}
                type="monotone"
                dataKey={item.key}
                name={item.label}
                stroke={color}
                strokeWidth={1.8}
                strokeDasharray={item.dashed ? "4 3" : undefined}
                yAxisId={axis}
                dot={false}
                activeDot={{ r: 3 }}
                connectNulls={false}
              />
            );
          })}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

export function BarChartSimple({
  data,
  xKey,
  series,
  height = 260,
  format,
  yFormat,
}: {
  data: Record<string, string | number | null>[];
  xKey: string;
  series: ChartSeries[];
  height?: number;
  format?: (value: number, key: string) => string;
  yFormat?: (value: number) => string;
}) {
  return (
    <div className="chart-box" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 8, right: 12, bottom: 4, left: 4 }}>
          <CartesianGrid stroke="var(--hair)" strokeDasharray="2 3" vertical={false} />
          <XAxis dataKey={xKey} tickLine={false} axisLine={{ stroke: "var(--hair)" }} />
          <YAxis tickLine={false} axisLine={false} width={62} tickFormatter={yFormat} />
          <Tooltip content={<TooltipCard format={format} />} />
          <Legend iconType="square" wrapperStyle={{ fontSize: 11 }} />
          {series.map((item, index) => (
            <Bar
              key={item.key}
              dataKey={item.key}
              name={item.label}
              fill={item.color ?? PALETTE[index % PALETTE.length]}
              radius={[2, 2, 0, 0]}
              maxBarSize={30}
            />
          ))}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

export function LegendNote({ children }: { children: ReactNode }) {
  return <p className="note tiny" style={{ marginTop: 6 }}>{children}</p>;
}
