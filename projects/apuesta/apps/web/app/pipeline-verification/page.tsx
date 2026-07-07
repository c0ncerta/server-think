"use client";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";

import type {
  AdminPipelineVerificationPhase,
  AdminPipelineVerificationResponse,
  CompetitionCode,
  VerificationStatus,
} from "@shared/types";
import { fetchAdminPipelineVerification } from "@/lib/api";
import { COMPETITIONS } from "@/lib/constants";
import { AdminInlineNotice } from "@/components/features/admin/AdminInlineNotice";
import { AdminPageHeader } from "@/components/features/admin/AdminPageHeader";
import { AdminSummaryCard } from "@/components/features/admin/AdminSummaryCard";
import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { SkeletonCard } from "@/components/ui/Skeleton";

const STATUS_TO_BADGE: Record<VerificationStatus, "success" | "warning" | "danger"> = {
  PASS: "success",
  WARN: "warning",
  FAIL: "danger",
};

function toSeasonUtc(now: Date): number {
  return now.getUTCMonth() >= 6 ? now.getUTCFullYear() : now.getUTCFullYear() - 1;
}

function safeValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  try {
    const raw = JSON.stringify(value);
    return raw.length > 180 ? `${raw.slice(0, 177)}...` : raw;
  } catch {
    return String(value);
  }
}

function normalizeDetails(phase: AdminPipelineVerificationPhase): Array<[string, string]> {
  return Object.entries(phase.details ?? {}).map(([key, value]) => [key, safeValue(value)]);
}

function overallLabel(response: AdminPipelineVerificationResponse): string {
  return `Temporada ${response.season} · Lookback odds ${response.odds_lookback_hours}h`;
}

export default function PipelineVerificationPage() {
  const defaultSeason = useMemo(() => toSeasonUtc(new Date()), []);
  const competitionCodes = useMemo<CompetitionCode[]>(
    () => COMPETITIONS.map((item) => item.code),
    [],
  );

  const query = useQuery({
    queryKey: ["admin", "pipeline-verification", defaultSeason, competitionCodes.join(","), 48],
    queryFn: () =>
      fetchAdminPipelineVerification({
        season: defaultSeason,
        competitions: competitionCodes,
        odds_lookback_hours: 48,
      }),
    refetchInterval: 60_000,
  });

  const response = query.data;

  return (
    <section className="space-y-4">
      <AdminPageHeader
        eyebrow="Admin Ops"
        title="Verificación por fases"
        description="Estado operativo del pipeline: configuración, base, partidos, odds, xG y última ingesta. Esta vista sirve como chequeo rápido antes de confiar en picks o lanzar remediación."
      />

      {query.isLoading ? (
        <div className="space-y-3">
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
        </div>
      ) : null}
      {query.isError ? (
        <AdminInlineNotice variant="danger">
          No se pudo cargar la verificación por fases.
        </AdminInlineNotice>
      ) : null}

      {response ? (
        <>
          <div className="grid gap-3 md:grid-cols-3">
            <AdminSummaryCard
              label="Overall status"
              value={response.overall_status}
              helper={overallLabel(response)}
              tone={STATUS_TO_BADGE[response.overall_status] === "danger" ? "danger" : STATUS_TO_BADGE[response.overall_status] === "warning" ? "warning" : "accent"}
            />
            <AdminSummaryCard
              label="Phases"
              value={String(response.phases.length)}
              helper="Bloques verificados en esta corrida."
            />
            <AdminSummaryCard
              label="Generated at"
              value={new Date(response.generated_at).toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" })}
              helper={new Date(response.generated_at).toLocaleDateString("es-ES")}
            />
          </div>

          <div className="space-y-3">
            {response.phases.map((phase) => (
              <article key={phase.key} className="expand-enter">
                <Card>
                  <CardHeader>
                    <CardTitle>{phase.label}</CardTitle>
                    <Badge variant={STATUS_TO_BADGE[phase.status]} dot>
                      {phase.status}
                    </Badge>
                  </CardHeader>
                  <p className="text-sm text-slate-300">{phase.summary}</p>

                  <div className="mt-3 grid grid-cols-1 gap-2 md:grid-cols-2">
                    {normalizeDetails(phase).map(([key, value]) => (
                      <div key={key} className="inspector-tile px-2 py-1">
                        <p className="text-xs text-slate-500">{key}</p>
                        <p className="font-mono text-xs text-slate-200">{value}</p>
                      </div>
                    ))}
                  </div>

                  {phase.recommendations.length > 0 ? (
                    <div className="mt-3">
                      <p className="text-xs font-semibold text-slate-300">Acciones recomendadas</p>
                      <ul className="mt-1 space-y-1 text-xs text-amber-300">
                        {phase.recommendations.map((item) => (
                          <li key={item} className="rounded-xl border border-warning/20 bg-warning/10 px-3 py-2">
                            {item}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </Card>
              </article>
            ))}
          </div>
        </>
      ) : null}
    </section>
  );
}
