"use client";

import { useState } from "react";
import { useSession } from "next-auth/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  fetchAdminAllowlist,
  fetchAdminSchedulerStatus,
  startAdminScheduler,
  stopAdminScheduler,
  upsertAdminAllowlistEntry,
} from "@/lib/api";
import { formatCompetitionCodes } from "@/lib/constants";
import { AdminInlineNotice } from "@/components/features/admin/AdminInlineNotice";
import { AdminPageHeader } from "@/components/features/admin/AdminPageHeader";
import { AdminSummaryCard } from "@/components/features/admin/AdminSummaryCard";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { QueryError } from "@/components/ui/QueryError";
import { SettingsIcon } from "@/components/icons";

function formatRuntimeDate(value: string | null): string {
  return value ? new Date(value).toLocaleString() : "—";
}

export default function SettingsPage() {
  const queryClient = useQueryClient();
  const { data: session } = useSession();
  const [email, setEmail] = useState("");

  const allowlistQuery = useQuery({
    queryKey: ["admin-allowlist"],
    queryFn: fetchAdminAllowlist,
  });

  const upsertMutation = useMutation({
    mutationFn: upsertAdminAllowlistEntry,
    onSuccess: async () => {
      setEmail("");
      await queryClient.invalidateQueries({ queryKey: ["admin-allowlist"] });
    },
  });

  const schedulerQuery = useQuery({
    queryKey: ["admin-scheduler-status"],
    queryFn: fetchAdminSchedulerStatus,
  });

  const schedulerMutation = useMutation({
    mutationFn: async (action: "start" | "stop") =>
      action === "start" ? startAdminScheduler() : stopAdminScheduler(),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["admin-scheduler-status"] });
    },
  });

  const allowlistItems = allowlistQuery.data?.items ?? [];
  const activeAdmins = allowlistItems.filter((item) => item.active).length;
  const bootstrapAdmins = allowlistItems.filter((item) => item.source === "bootstrap").length;
  const schedulerStatus = schedulerQuery.data;
  const schedulerRunning = schedulerStatus?.running ?? false;

  return (
    <section className="space-y-6">
      <AdminPageHeader
        eyebrow="Admin Access"
        title="Ajustes"
        description="Gestiona la allowlist admin y revisa que el acceso privado está listo para staging y producción. Esta pantalla es la fuente operativa para decidir quién puede entrar en la zona privada."
        actions={
          <Card padding="sm" className="min-w-[260px] space-y-2">
            <p className="text-xs uppercase tracking-[0.16em] text-text-dim">Sesión actual</p>
            <p className="text-sm font-semibold text-text-primary">{session?.user?.email || "No disponible"}</p>
            <Badge variant="success">{session?.user?.role || "admin"}</Badge>
          </Card>
        }
      />

      <div className="grid gap-3 md:grid-cols-4">
        <AdminSummaryCard
          label="Allowlist total"
          value={String(allowlistItems.length)}
          helper="Entradas visibles en allowlist."
        />
        <AdminSummaryCard
          label="Active admins"
          value={String(activeAdmins)}
          helper="Admins activos hoy."
          tone="accent"
        />
        <AdminSummaryCard
          label="Bootstrap admins"
          value={String(bootstrapAdmins)}
          helper="Gestionados desde variables de entorno."
        />
        <AdminSummaryCard
          label="Session role"
          value={session?.user?.role || "admin"}
          helper={session?.user?.email || "No disponible"}
        />
      </div>

      <div className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
        <Card padding="lg" className="space-y-4">
          <div className="space-y-1">
            <h2 className="text-lg font-bold text-text-primary">Allowlist admin</h2>
            <p className="text-sm text-text-secondary">
              Los correos en esta lista pueden recibir codigo y abrir Ajustes, Winamax Manual y el resto de paginas
              privadas.
            </p>
          </div>

          <div className="grid gap-3 sm:grid-cols-[1fr_auto]">
            <Input
              id="allowlist-email"
              type="email"
              label="Nuevo admin"
              placeholder="nuevo-admin@email.com"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
            <div className="flex items-end">
              <Button
                loading={upsertMutation.isPending}
                disabled={!email.trim()}
                onClick={() => upsertMutation.mutate({ email, role: "admin", active: true })}
              >
                Anadir
              </Button>
            </div>
          </div>

          {upsertMutation.isError ? (
            <AdminInlineNotice variant="danger">
              {upsertMutation.error instanceof Error ? upsertMutation.error.message : "No se pudo guardar el admin."}
            </AdminInlineNotice>
          ) : null}

          {allowlistQuery.isError ? (
            <QueryError error={allowlistQuery.error} fallbackMessage="No se pudo cargar la allowlist admin." />
          ) : (
            <div className="space-y-3">
              {(allowlistQuery.data?.items ?? []).map((item) => {
                const isBootstrap = item.source === "bootstrap";
                return (
                  <div
                    key={`${item.source}-${item.email}`}
                    className="surface-content flex flex-wrap items-center justify-between gap-3 rounded-[1.4rem] px-4 py-3"
                  >
                    <div className="space-y-1">
                      <p className="text-sm font-semibold text-text-primary">{item.email}</p>
                      <div className="flex flex-wrap gap-2">
                        <Badge variant={isBootstrap ? "warning" : "neutral"}>{item.source}</Badge>
                        <Badge variant={item.active ? "success" : "danger"}>{item.active ? "activo" : "inactivo"}</Badge>
                      </div>
                    </div>
                    {!isBootstrap ? (
                      <Button
                        variant={item.active ? "secondary" : "primary"}
                        size="sm"
                        loading={upsertMutation.isPending}
                        onClick={() =>
                          upsertMutation.mutate({
                            email: item.email,
                            role: item.role,
                            active: !item.active,
                          })
                        }
                      >
                        {item.active ? "Desactivar" : "Reactivar"}
                      </Button>
                    ) : (
                      <p className="text-xs text-text-dim">Gestionado por `ADMIN_BOOTSTRAP_EMAILS`</p>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </Card>

        <div className="space-y-6">
          <Card padding="lg" className="space-y-4">
            <div className="space-y-1">
              <h2 className="text-lg font-bold text-text-primary">Control runtime</h2>
              <p className="text-sm text-text-secondary">
                Estado del scheduler interno para refresh automáticos. Úsalo para pausar staging, reanudar producción o inspeccionar el último pulso.
              </p>
            </div>

            {schedulerQuery.isError ? (
              <QueryError error={schedulerQuery.error} fallbackMessage="No se pudo cargar el estado del scheduler." />
            ) : (
              <>
                <div className="grid gap-3 sm:grid-cols-3">
                  <AdminSummaryCard
                    label="Scheduler"
                    value={schedulerQuery.isLoading ? "…" : schedulerRunning ? "running" : "stopped"}
                    helper={schedulerQuery.isLoading ? "Cargando estado..." : "Controla refrescos periódicos internos."}
                    tone={schedulerRunning ? "accent" : "warning"}
                  />
                  <AdminSummaryCard
                    label="Next matches"
                    value={schedulerQuery.isLoading ? "…" : formatRuntimeDate(schedulerStatus?.matches.next_run_at ?? null)}
                    helper={schedulerQuery.isLoading ? "Esperando scheduler..." : `${schedulerStatus?.matches.runs_completed ?? 0} ciclos completados`}
                  />
                  <AdminSummaryCard
                    label="Next odds"
                    value={schedulerQuery.isLoading ? "…" : formatRuntimeDate(schedulerStatus?.odds.next_run_at ?? null)}
                    helper={schedulerQuery.isLoading ? "Esperando scheduler..." : `${schedulerStatus?.odds.runs_completed ?? 0} ciclos completados`}
                  />
                </div>

                {schedulerStatus ? (
                  <AdminInlineNotice>
                    Scope automático activo: <span className="font-mono">{formatCompetitionCodes(schedulerStatus.scope.competitions) || "—"}</span>
                    {" · "}mercados <span className="font-mono">{schedulerStatus.scope.markets.join(", ") || "—"}</span>
                    {" · "}season <span className="font-mono">{schedulerStatus.scope.season}</span>
                    {" · "}startup refresh {schedulerStatus.scope.auto_refresh_on_start ? "on" : "off"}
                  </AdminInlineNotice>
                ) : null}

                <div className="flex flex-wrap gap-2">
                  <Button
                    onClick={() => schedulerMutation.mutate("start")}
                    loading={schedulerMutation.isPending && schedulerMutation.variables === "start"}
                    disabled={schedulerRunning}
                  >
                    Arrancar scheduler
                  </Button>
                  <Button
                    variant="secondary"
                    onClick={() => schedulerMutation.mutate("stop")}
                    loading={schedulerMutation.isPending && schedulerMutation.variables === "stop"}
                    disabled={!schedulerRunning}
                  >
                    Parar scheduler
                  </Button>
                </div>

                {schedulerMutation.isError ? (
                  <AdminInlineNotice variant="danger">
                    {schedulerMutation.error instanceof Error ? schedulerMutation.error.message : "No se pudo actualizar el scheduler."}
                  </AdminInlineNotice>
                ) : null}

                {schedulerStatus ? (
                  <div className="grid gap-3 text-sm text-text-secondary">
                    <div className="surface-content rounded-[1.4rem] p-4">
                      <p className="font-semibold text-text-primary">Matches cycle</p>
                      <p className="mt-1">Intervalo {schedulerStatus.matches.interval_minutes} min · última {formatRuntimeDate(schedulerStatus.matches.last_run_at)}</p>
                      <p className="mt-1">Próxima {formatRuntimeDate(schedulerStatus.matches.next_run_at)}</p>
                      <p className="mt-1 text-xs text-text-dim">{schedulerStatus.matches.last_error || "Sin error reciente."}</p>
                    </div>
                    <div className="surface-content rounded-[1.4rem] p-4">
                      <p className="font-semibold text-text-primary">Odds cycle</p>
                      <p className="mt-1">Intervalo {schedulerStatus.odds.interval_minutes} min · última {formatRuntimeDate(schedulerStatus.odds.last_run_at)}</p>
                      <p className="mt-1">Próxima {formatRuntimeDate(schedulerStatus.odds.next_run_at)}</p>
                      <p className="mt-1 text-xs text-text-dim">{schedulerStatus.odds.last_error || "Sin error reciente."}</p>
                    </div>
                    <div className="surface-content rounded-[1.4rem] p-4">
                      <p className="font-semibold text-text-primary">Scope efectivo</p>
                      <p className="mt-1">Competiciones {formatCompetitionCodes(schedulerStatus.scope.competitions) || "—"}</p>
                      <p className="mt-1">Mercados {schedulerStatus.scope.markets.join(", ") || "—"}</p>
                      <p className="mt-1 text-xs text-text-dim">
                        Season {schedulerStatus.scope.season} · startup refresh {schedulerStatus.scope.auto_refresh_on_start ? "on" : "off"}
                      </p>
                    </div>
                  </div>
                ) : null}
              </>
            )}
          </Card>

          <Card padding="lg" className="space-y-4">
            <div className="space-y-1">
              <h2 className="text-lg font-bold text-text-primary">Checklist de despliegue</h2>
              <p className="text-sm text-text-secondary">Puntos que deben quedar cerrados antes de staging y produccion.</p>
            </div>
            <div className="space-y-3 text-sm text-text-secondary">
              <div className="surface-content rounded-[1.4rem] p-4">
                <p className="font-semibold text-text-primary">Vercel</p>
                <p className="mt-1">Configura `NEXTAUTH_SECRET`, `NEXTAUTH_URL`, `ADMIN_AUTH_TOKEN_SECRET` y la URL publica del API.</p>
              </div>
              <div className="surface-content rounded-[1.4rem] p-4">
                <p className="font-semibold text-text-primary">Render</p>
                <p className="mt-1">Usa `AUTO_REFRESH_ON_START=false`, scheduler controlado y CORS limitado a tus dominios Vercel.</p>
              </div>
              <div className="surface-content rounded-[1.4rem] p-4">
                <p className="font-semibold text-text-primary">Neon</p>
                <p className="mt-1">Mantén una base por entorno y usa ramas solo para migraciones y pruebas puntuales.</p>
              </div>
            </div>
          </Card>
        </div>
      </div>
    </section>
  );
}
