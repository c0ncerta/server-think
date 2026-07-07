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
} from "recharts";

interface MetricComparison {
  signal: string;
  filteredBrier: number | null;
  filteredEce: number | null;
  filteredMaxGap: number | null;
  allBrier: number | null;
  allEce: number | null;
  allMaxGap: number | null;
}

interface CalibrationMetricsBarProps {
  data: MetricComparison[];
}

interface BarPoint {
  name: string;
  filtered: number;
  all: number;
}

function metricColor(value: number): string {
  if (value <= 0.05) return "#34d399";   // emerald-400
  if (value <= 0.10) return "#fbbf24";   // amber-400
  if (value <= 0.20) return "#f97316";   // orange-400
  return "#ef4444";                       // red-400
}

function CustomTooltip({ active, payload, label }: { active?: boolean; payload?: Array<{ name: string; value: number; fill: string }>; label?: string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-white/10 bg-slate-900/95 px-3 py-2 text-xs shadow-float backdrop-blur-sm">
      <p className="font-semibold text-slate-200 mb-1">{label}</p>
      {payload.map((p) => (
        <p key={p.name} style={{ color: p.fill || "#94a3b8" }}>
          {p.name === "filtered" ? "Filtrado" : "Todos"}: {p.value.toFixed(4)}
        </p>
      ))}
    </div>
  );
}

export function CalibrationMetricsBar({ data }: CalibrationMetricsBarProps) {
  if (data.length === 0) return null;

  // Pick first signal for display
  const d = data[0];
  const chartData: BarPoint[] = [
    { name: "Brier", filtered: d.filteredBrier ?? 0, all: d.allBrier ?? 0 },
    { name: "ECE", filtered: d.filteredEce ?? 0, all: d.allEce ?? 0 },
    { name: "Max Gap", filtered: d.filteredMaxGap ?? 0, all: d.allMaxGap ?? 0 },
  ].filter((row) => row.filtered > 0 || row.all > 0);

  if (chartData.length === 0) return null;

  return (
    <div className="space-y-2">
      <p className="text-xs font-semibold text-slate-300">
        Métricas de Calibración — {d.signal === "blended_prob" ? "Blended" : "Model"} Prob
      </p>

      <ResponsiveContainer width="100%" height={180}>
        <BarChart data={chartData} margin={{ top: 8, right: 8, bottom: 8, left: 0 }} barGap={4}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" vertical={false} />
          <XAxis
            dataKey="name"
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
          <Bar dataKey="filtered" name="filtered" radius={[4, 4, 0, 0]} maxBarSize={32}>
            {chartData.map((entry, idx) => (
              <Cell key={`f-${idx}`} fill={metricColor(entry.filtered)} fillOpacity={0.85} />
            ))}
          </Bar>
          <Bar dataKey="all" name="all" radius={[4, 4, 0, 0]} maxBarSize={32}>
            {chartData.map((entry, idx) => (
              <Cell key={`a-${idx}`} fill={metricColor(entry.all)} fillOpacity={0.45} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>

      <div className="flex justify-center gap-4 text-[10px] text-slate-500">
        <span className="flex items-center gap-1">
          <span className="inline-block h-2 w-2 rounded-sm bg-emerald-400/85" /> Filtrado
        </span>
        <span className="flex items-center gap-1">
          <span className="inline-block h-2 w-2 rounded-sm bg-emerald-400/45" /> Todos
        </span>
        <span className="ml-2 flex items-center gap-1">
          <span className="inline-block h-2 w-2 rounded-sm bg-emerald-400" /> &le;0.05
        </span>
        <span className="flex items-center gap-1">
          <span className="inline-block h-2 w-2 rounded-sm bg-amber-400" /> &le;0.10
        </span>
        <span className="flex items-center gap-1">
          <span className="inline-block h-2 w-2 rounded-sm bg-red-400" /> &gt;0.20
        </span>
      </div>
    </div>
  );
}
