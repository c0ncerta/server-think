"use client";

import { useState } from "react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ResponsiveContainer,
  Legend,
} from "recharts";

interface BinRow {
  binIndex: number;
  binLabel: string;
  filteredCount: number;
  filteredAvgPredictedProb: number | null;
  filteredEmpiricalHitRate: number | null;
  allCount: number;
  allAvgPredictedProb: number | null;
  allEmpiricalHitRate: number | null;
}

interface CalibrationCurveProps {
  bins: BinRow[];
  signalLabel: string;
}

interface ChartPoint {
  predicted: number;
  filtered: number | null;
  all: number | null;
  filteredCount: number;
  allCount: number;
  binLabel: string;
}

function CustomTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload: ChartPoint }> }) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="rounded-lg border border-white/10 bg-slate-900/95 px-3 py-2 text-xs shadow-float backdrop-blur-sm">
      <p className="font-semibold text-slate-200">{d.binLabel}</p>
      <p className="text-slate-400">Predicho: {(d.predicted * 100).toFixed(1)}%</p>
      {d.filtered != null && (
        <p className="text-accent">
          Filtrado: {(d.filtered * 100).toFixed(1)}% <span className="text-slate-500">({d.filteredCount} picks)</span>
        </p>
      )}
      {d.all != null && (
        <p className="text-blue-400">
          Todos: {(d.all * 100).toFixed(1)}% <span className="text-slate-500">({d.allCount} picks)</span>
        </p>
      )}
    </div>
  );
}

export function CalibrationCurve({ bins, signalLabel }: CalibrationCurveProps) {
  const [showFiltered, setShowFiltered] = useState(true);
  const [showAll, setShowAll] = useState(true);

  const data: ChartPoint[] = bins.map((b) => ({
    predicted: b.filteredAvgPredictedProb ?? b.allAvgPredictedProb ?? b.binIndex / 10,
    filtered: b.filteredEmpiricalHitRate,
    all: b.allEmpiricalHitRate,
    filteredCount: b.filteredCount,
    allCount: b.allCount,
    binLabel: b.binLabel,
  }));

  if (data.length === 0) return null;

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <p className="text-xs font-semibold text-slate-300">
          Curva de Calibración — {signalLabel}
        </p>
        <div className="flex gap-3">
          <label className="flex items-center gap-1.5 text-[10px] text-slate-400 cursor-pointer">
            <input
              type="checkbox"
              checked={showFiltered}
              onChange={(e) => setShowFiltered(e.target.checked)}
              className="h-3 w-3 rounded border-white/20 bg-white/5 accent-[#00E5A0]"
            />
            Filtrado
          </label>
          <label className="flex items-center gap-1.5 text-[10px] text-slate-400 cursor-pointer">
            <input
              type="checkbox"
              checked={showAll}
              onChange={(e) => setShowAll(e.target.checked)}
              className="h-3 w-3 rounded border-white/20 bg-white/5 accent-blue-400"
            />
            Todos
          </label>
        </div>
      </div>

      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={data} margin={{ top: 8, right: 8, bottom: 8, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
          <XAxis
            dataKey="predicted"
            type="number"
            domain={[0, 1]}
            tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`}
            tick={{ fill: "#64748b", fontSize: 10 }}
            axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
            tickLine={false}
          />
          <YAxis
            type="number"
            domain={[0, 1]}
            tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`}
            tick={{ fill: "#64748b", fontSize: 10 }}
            axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
            tickLine={false}
            width={40}
          />
          <Tooltip content={<CustomTooltip />} />
          {/* Perfect calibration line */}
          <ReferenceLine
            segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]}
            stroke="rgba(255,255,255,0.15)"
            strokeDasharray="6 4"
            strokeWidth={1}
          />
          {showFiltered && (
            <Line
              type="monotone"
              dataKey="filtered"
              stroke="#00E5A0"
              strokeWidth={2}
              dot={{ r: 4, fill: "#00E5A0", strokeWidth: 0 }}
              activeDot={{ r: 6 }}
              connectNulls
              name="Filtrado"
            />
          )}
          {showAll && (
            <Line
              type="monotone"
              dataKey="all"
              stroke="#60a5fa"
              strokeWidth={2}
              dot={{ r: 4, fill: "#60a5fa", strokeWidth: 0 }}
              activeDot={{ r: 6 }}
              connectNulls
              name="Todos"
            />
          )}
        </LineChart>
      </ResponsiveContainer>

      <p className="text-center text-[10px] text-slate-600">
        X = probabilidad predicha · Y = hit rate empírico · línea punteada = calibración perfecta
      </p>
    </div>
  );
}
