"use client";

import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
  LabelList,
} from "recharts";

interface SegmentRow {
  segment: string;
  picks: number;
  hitRate: number | null;
  roiPct: number | null;
  calibrationSamples: number;
  ece: number | null;
}

interface SegmentCalibrationChartProps {
  rows: SegmentRow[];
  title: string;
}

interface ChartPoint {
  segment: string;
  ece: number;
  hitRate: number;
  picks: number;
}

function eceColor(value: number): string {
  if (value <= 0.05) return "#34d399";
  if (value <= 0.10) return "#fbbf24";
  if (value <= 0.15) return "#f97316";
  return "#ef4444";
}

function CustomTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload: ChartPoint }> }) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="rounded-lg border border-white/10 bg-slate-900/95 px-3 py-2 text-xs shadow-float backdrop-blur-sm">
      <p className="font-semibold text-slate-200">{d.segment}</p>
      <p className="text-amber-400">ECE: {d.ece.toFixed(4)}</p>
      <p className="text-slate-400">Hit Rate: {(d.hitRate * 100).toFixed(1)}%</p>
      <p className="text-slate-500">{d.picks} picks</p>
    </div>
  );
}

export function SegmentCalibrationChart({ rows, title }: SegmentCalibrationChartProps) {
  const data: ChartPoint[] = rows
    .filter((r) => r.ece != null && r.ece > 0)
    .map((r) => ({
      segment: r.segment,
      ece: r.ece!,
      hitRate: r.hitRate ?? 0,
      picks: r.picks,
    }));

  if (data.length === 0) return null;

  return (
    <div className="space-y-2">
      <p className="text-xs font-semibold text-slate-300">{title}</p>

      <ResponsiveContainer width="100%" height={160}>
        <BarChart data={data} margin={{ top: 16, right: 8, bottom: 8, left: 0 }} barGap={8}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" vertical={false} />
          <XAxis
            dataKey="segment"
            tick={{ fill: "#94a3b8", fontSize: 10 }}
            axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
            tickLine={false}
          />
          <YAxis
            tick={{ fill: "#64748b", fontSize: 10 }}
            axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
            tickLine={false}
            width={45}
            tickFormatter={(v: number) => v.toFixed(2)}
          />
          <Tooltip content={<CustomTooltip />} />
          <Bar dataKey="ece" radius={[4, 4, 0, 0]} maxBarSize={48}>
            {data.map((entry, idx) => (
              <Cell key={idx} fill={eceColor(entry.ece)} fillOpacity={0.8} />
            ))}
            <LabelList
              dataKey="picks"
              position="top"
              formatter={(v: unknown) => `${v}p`}
              style={{ fill: "#64748b", fontSize: 9 }}
            />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
