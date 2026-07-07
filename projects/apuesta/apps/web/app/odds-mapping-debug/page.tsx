"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { CompetitionCode } from "@shared/types";
import { createTeamMap, fetchAdminOddsMappingDebug } from "@/lib/api";
import { COMPETITIONS } from "@/lib/constants";
import { AdminInlineNotice } from "@/components/features/admin/AdminInlineNotice";
import { AdminPageHeader } from "@/components/features/admin/AdminPageHeader";
import { AdminSummaryCard } from "@/components/features/admin/AdminSummaryCard";
import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { SkeletonCard } from "@/components/ui/Skeleton";
import { EmptyState } from "@/components/ui/EmptyState";
import { Button } from "@/components/ui/Button";
import { useToast } from "@/components/ui/Toast";

function currentSeasonUtc(now: Date): number {
  return now.getUTCMonth() >= 6 ? now.getUTCFullYear() : now.getUTCFullYear() - 1;
}

export default function OddsMappingDebugPage() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const season = useMemo(() => currentSeasonUtc(new Date()), []);
  const competitions = useMemo<CompetitionCode[]>(
    () => COMPETITIONS.map((item) => item.code),
    [],
  );
  const [selectedCandidateByIssue, setSelectedCandidateByIssue] = useState<Record<string, number>>({});
  const [rowFeedback, setRowFeedback] = useState<Record<string, { status: "idle" | "saving" | "saved" | "error"; message?: string }>>({});

  const query = useQuery({
    queryKey: ["admin", "odds-mapping-debug", season, competitions.join(","), 30],
    queryFn: () =>
      fetchAdminOddsMappingDebug({
        season,
        competitions,
        window_days: 30,
        events_limit: 1000,
        issues_limit: 30,
        match_link_samples: 20,
      }),
    refetchInterval: 60_000,
  });

  const data = query.data;
  const sortedIssues = useMemo(() => {
    return [...(data?.issues ?? [])].sort((left, right) => {
      if (right.occurrences !== left.occurrences) return right.occurrences - left.occurrences;
      if (right.not_found_count !== left.not_found_count) return right.not_found_count - left.not_found_count;
      return right.ambiguous_count - left.ambiguous_count;
    });
  }, [data?.issues]);
  const mappingMutation = useMutation({
    mutationFn: async ({ sourceTeamName, teamId }: { sourceTeamName: string; teamId: number }) => {
      return createTeamMap({
        source: "odds-api",
        source_name: sourceTeamName,
        team_id: teamId,
      });
    },
    onSuccess: async (mapping, variables) => {
      const issue = sortedIssues.find((item) => item.source_team_name === variables.sourceTeamName);
      const candidate = issue?.candidate_teams.find((item) => item.team_id === variables.teamId);
      setRowFeedback((current) => ({
        ...current,
        [variables.sourceTeamName]: {
          status: "saved",
          message: `TeamMap creado para ${variables.sourceTeamName} -> ${candidate?.official_name ?? variables.teamId}`,
        },
      }));
      toast("success", `TeamMap creado para ${variables.sourceTeamName} -> ${candidate?.official_name ?? mapping.team_id}`);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["admin", "odds-mapping-debug"] }),
        queryClient.invalidateQueries({ queryKey: ["admin", "drift-monitor"] }),
        queryClient.invalidateQueries({ queryKey: ["admin", "ingest-diagnostics-runs"] }),
      ]);
    },
    onError: (error, variables) => {
      const message = error instanceof Error ? error.message : "No se pudo crear el TeamMap.";
      setRowFeedback((current) => ({
        ...current,
        [variables.sourceTeamName]: {
          status: "error",
          message,
        },
      }));
      toast("error", message);
    },
  });

  function resolveSelectedTeamId(sourceTeamName: string, fallbackTeamId: number | null): number | null {
    const selected = selectedCandidateByIssue[sourceTeamName];
    if (selected != null) return selected;
    return fallbackTeamId;
  }

  function handleCreateTeamMap(sourceTeamName: string, fallbackTeamId: number | null) {
    const teamId = resolveSelectedTeamId(sourceTeamName, fallbackTeamId);
    if (teamId == null) return;
    setRowFeedback((current) => ({
      ...current,
      [sourceTeamName]: {
        status: "saving",
      },
    }));
    mappingMutation.mutate({ sourceTeamName, teamId });
  }

  return (
    <section className="space-y-4">
      <AdminPageHeader
        eyebrow="Admin Diagnostics"
        title="Debug mapping odds"
        description="Equipos de los providers de odds que no mapean bien y por eso no se insertan cuotas. Esta vista te ayuda a priorizar alias, candidatos y problemas de match-link."
      />

      <AdminInlineNotice>
        Flujo recomendado: resuelve primero los equipos con más ocurrencias, crea el <span className="font-mono">TeamMap</span>, relanza
        un refresh y revisa <span className="font-mono">refresh_health</span> junto con <span className="font-mono">drift-monitor</span>.
      </AdminInlineNotice>

      {query.isLoading ? <SkeletonCard /> : null}
      {query.isError ? (
        <AdminInlineNotice variant="danger">
          No se pudo cargar el diagnóstico de mapping.
        </AdminInlineNotice>
      ) : null}

      {data ? (
        <>
          <div className="grid grid-cols-2 gap-2 md:grid-cols-4 xl:grid-cols-8">
            <AdminSummaryCard label="Eventos" value={String(data.events_requested)} />
            <AdminSummaryCard label="En scope" value={String(data.events_in_scope)} />
            <AdminSummaryCard label="Out scope" value={String(data.events_out_of_scope)} />
            <AdminSummaryCard label="Map fail" value={String(data.events_mapping_failed)} tone={data.events_mapping_failed > 0 ? "warning" : "accent"} />
            <AdminSummaryCard label="Ambiguous" value={String(data.events_mapping_ambiguous)} tone={data.events_mapping_ambiguous > 0 ? "warning" : "accent"} />
            <AdminSummaryCard label="Link fail" value={String(data.events_match_link_failed)} tone={data.events_match_link_failed > 0 ? "warning" : "accent"} />
            <AdminSummaryCard label="Match ok" value={String(data.events_mapped_to_match)} tone="accent" />
            <AdminSummaryCard label="Issues" value={String(data.issues.length)} helper={`Season ${data.season}`} />
          </div>

          <Card>
            <p className="text-xs text-slate-400">
              Temporada {data.season} · ventana {data.window_days} días · generado{" "}
              {new Date(data.generated_at).toLocaleString()}
            </p>
            {data.warnings.length > 0 ? (
              <p className="mt-2 text-xs text-amber-300">
                Warnings provider: {data.warnings.slice(0, 3).join(" · ")}
              </p>
            ) : null}
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Top equipos no mapeados</CardTitle>
            </CardHeader>
            {sortedIssues.length === 0 ? (
              <EmptyState
                title="Sin incidencias de mapping en la ventana actual."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full text-xs">
                  <thead className="text-left text-slate-400">
                    <tr>
                      <th className="px-2 py-1">Source team</th>
                      <th className="px-2 py-1 text-right">Occ</th>
                      <th className="px-2 py-1 text-right">Not found</th>
                      <th className="px-2 py-1 text-right">Ambiguous</th>
                      <th className="px-2 py-1">Leagues</th>
                      <th className="px-2 py-1">Top candidate</th>
                      <th className="px-2 py-1">Recomendación</th>
                      <th className="px-2 py-1">Acción</th>
                    </tr>
                  </thead>
                  <tbody className="table-row-hover">
                    {sortedIssues.map((issue) => {
                      const candidate = issue.candidate_teams[0];
                      const selectedTeamId = resolveSelectedTeamId(issue.source_team_name, candidate?.team_id ?? null);
                      const feedback = rowFeedback[issue.source_team_name];
                      return (
                        <tr key={issue.source_team_name} className="border-t border-white/5 align-top">
                          <td className="px-2 py-1">
                            <p className="font-medium text-slate-100">{issue.source_team_name}</p>
                            <p className="font-mono text-xs text-slate-500">{issue.canonical_name || "—"}</p>
                          </td>
                          <td className="px-2 py-1 text-right font-mono text-slate-200">{issue.occurrences}</td>
                          <td className="px-2 py-1 text-right font-mono text-slate-300">{issue.not_found_count}</td>
                          <td className="px-2 py-1 text-right font-mono text-slate-300">{issue.ambiguous_count}</td>
                          <td className="px-2 py-1 text-slate-300">{issue.example_leagues.join(", ") || "—"}</td>
                          <td className="px-2 py-1">
                            {candidate ? (
                              <div>
                                <p className="text-slate-100">{candidate.official_name}</p>
                                <p className="font-mono text-xs text-slate-500">
                                  score {candidate.score.toFixed(3)} · {candidate.match_reason}
                                </p>
                              </div>
                            ) : (
                              <span className="text-slate-500">sin candidato</span>
                            )}
                          </td>
                          <td className="px-2 py-1 text-amber-300">{issue.recommendation ?? "—"}</td>
                          <td className="px-2 py-1">
                            <div className="space-y-2">
                              {issue.candidate_teams.length > 1 ? (
                                <select
                                  aria-label={`Seleccionar candidato ${issue.source_team_name}`}
                                  className="dense-input w-full rounded-[0.9rem] px-2 py-1 text-xs text-slate-100"
                                  value={selectedTeamId ?? ""}
                                  onChange={(event) => {
                                    const value = Number(event.target.value);
                                    setSelectedCandidateByIssue((current) => ({
                                      ...current,
                                      [issue.source_team_name]: value,
                                    }));
                                  }}
                                >
                                  {issue.candidate_teams.map((item) => (
                                    <option key={`${issue.source_team_name}-${item.team_id}`} value={item.team_id}>
                                      {item.official_name} · {item.match_reason}
                                    </option>
                                  ))}
                                </select>
                              ) : null}
                              <Button
                                variant="secondary"
                                size="sm"
                                loading={feedback?.status === "saving"}
                                disabled={!selectedTeamId || feedback?.status === "saved"}
                                onClick={() => handleCreateTeamMap(issue.source_team_name, candidate?.team_id ?? null)}
                              >
                                {feedback?.status === "saved" ? "TeamMap creado" : "Crear TeamMap"}
                              </Button>
                              {feedback?.message ? (
                                <p className={`text-[11px] ${feedback.status === "error" ? "text-red-300" : "text-emerald-300"}`}>
                                  {feedback.message}
                                </p>
                              ) : !issue.candidate_teams.length ? (
                                <p className="text-[11px] text-slate-500">Sin candidatos suficientes para persistir mapping.</p>
                              ) : null}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Muestras de match-link fail</CardTitle>
            </CardHeader>
            {data.match_link_failures.length === 0 ? (
              <p className="text-xs text-slate-400">Sin fallos de link en la muestra actual.</p>
            ) : (
              <div className="space-y-2">
                {data.match_link_failures.map((item) => (
                  <div key={`${item.event_id}-${item.home_team_id}-${item.away_team_id}`} className="inspector-tile px-2 py-1">
                    <p className="text-xs text-slate-200">
                      {item.home_team_name} vs {item.away_team_name} · {item.league_name ?? "sin liga"}
                    </p>
                    <p className="font-mono text-xs text-slate-500">
                      event {item.event_id} · comp {item.inferred_competition ?? "?"} · kickoff{" "}
                      {new Date(item.kickoff_utc).toLocaleString()}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </>
      ) : null}
    </section>
  );
}
