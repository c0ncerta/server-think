import { fetchTrafficEvents, fetchTrafficSummary } from "@/lib/api";
import { parseTrafficSites } from "@/lib/sites";
import type { TrafficTopMetricItem } from "@/lib/types";

export const dynamic = "force-dynamic";

type SearchParams = {
  site?: string;
  window?: string;
  event?: string;
  outcome?: string;
  path?: string;
  ip?: string;
};

const WINDOW_OPTIONS = [
  { label: "1h", value: 1 },
  { label: "24h", value: 24 },
  { label: "7d", value: 168 },
];

function resolveWindowHours(value: string | undefined): number {
  const parsed = Number(value);
  if (!Number.isFinite(parsed) || parsed < 1) {
    return 24;
  }
  return Math.min(parsed, 24 * 30);
}

function trimSearchValue(value: string | undefined): string | undefined {
  const clean = value?.trim();
  return clean ? clean : undefined;
}

function MiniList({ title, items }: { title: string; items: TrafficTopMetricItem[] }) {
  return (
    <section className="panel-shell rounded-[1.75rem] p-5">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-sm font-semibold uppercase tracking-[0.24em] text-fog">{title}</h2>
        <span className="font-mono text-xs text-fog">{items.length} items</span>
      </div>
      <div className="mt-4 space-y-3">
        {items.length === 0 ? (
          <p className="text-sm text-fog">Sin datos en esta ventana.</p>
        ) : (
          items.map((item) => (
            <div key={`${title}-${item.value}`} className="rounded-2xl border border-line/60 bg-white/[0.03] px-4 py-3">
              <div className="flex items-center justify-between gap-3">
                <p className="min-w-0 truncate text-sm font-medium text-ink">{item.value}</p>
                <span className="font-mono text-xs text-signal">{item.count}</span>
              </div>
            </div>
          ))
        )}
      </div>
    </section>
  );
}

export default async function TrafficPanelPage({
  searchParams,
}: {
  searchParams: SearchParams;
}) {
  const sites = parseTrafficSites(process.env.TRAFFIC_PANEL_SITES);
  const requestedSite = trimSearchValue(searchParams.site)?.toLowerCase();
  const site = sites.find((item) => item.key === requestedSite) ?? sites[0];
  const windowHours = resolveWindowHours(searchParams.window);
  const filters = {
    event: trimSearchValue(searchParams.event),
    outcome: trimSearchValue(searchParams.outcome),
    pathContains: trimSearchValue(searchParams.path),
    clientIp: trimSearchValue(searchParams.ip),
  };

  const [summary, events] = await Promise.all([
    fetchTrafficSummary(site.key, windowHours),
    fetchTrafficEvents({
      siteKey: site.key,
      windowHours,
      ...filters,
      limit: 120,
    }),
  ]);

  return (
    <main className="data-grid min-h-screen px-5 py-8 sm:px-8 lg:px-12">
      <div className="mx-auto max-w-7xl">
        <header className="panel-shell relative overflow-hidden rounded-[2rem] px-6 py-7 sm:px-8">
          <div className="absolute inset-y-0 right-0 w-1/3 bg-gradient-to-l from-signal/10 to-transparent" />
          <p className="font-mono text-xs uppercase tracking-[0.32em] text-cyan">Private observatory</p>
          <div className="mt-4 flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
            <div className="max-w-3xl">
              <h1 className="text-4xl font-semibold tracking-[-0.04em] text-ink sm:text-5xl">
                Panel de tráfico y seguridad
              </h1>
              <p className="mt-3 max-w-2xl text-sm leading-6 text-fog sm:text-base">
                Vista agregada de actividad útil para incidentes, accesos sensibles y ruido operativo.
                Está aislado de la app principal para seguir entrando aunque Apuesta falle.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-2xl border border-line/60 bg-white/[0.03] px-4 py-3">
                <p className="font-mono text-[11px] uppercase tracking-[0.24em] text-fog">Site</p>
                <p className="mt-2 text-lg font-semibold text-ink">{site.label}</p>
              </div>
              <div className="rounded-2xl border border-line/60 bg-white/[0.03] px-4 py-3">
                <p className="font-mono text-[11px] uppercase tracking-[0.24em] text-fog">Eventos</p>
                <p className="mt-2 text-lg font-semibold text-ink">{summary.total_events}</p>
              </div>
              <div className="rounded-2xl border border-line/60 bg-white/[0.03] px-4 py-3">
                <p className="font-mono text-[11px] uppercase tracking-[0.24em] text-fog">IPs</p>
                <p className="mt-2 text-lg font-semibold text-ink">{summary.unique_ips}</p>
              </div>
              <div className="rounded-2xl border border-line/60 bg-white/[0.03] px-4 py-3">
                <p className="font-mono text-[11px] uppercase tracking-[0.24em] text-fog">Ventana</p>
                <p className="mt-2 text-lg font-semibold text-ink">{windowHours}h</p>
              </div>
            </div>
          </div>
        </header>

        <section className="panel-shell mt-6 rounded-[2rem] p-5 sm:p-6">
          <form className="grid gap-4 lg:grid-cols-[1.1fr_0.8fr_0.8fr_1fr_1fr_auto]">
            <label className="space-y-2">
              <span className="font-mono text-[11px] uppercase tracking-[0.24em] text-fog">Site</span>
              <select
                name="site"
                defaultValue={site.key}
                className="w-full rounded-2xl border border-line/70 bg-panel px-4 py-3 text-sm text-ink"
              >
                {sites.map((item) => (
                  <option key={item.key} value={item.key}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-2">
              <span className="font-mono text-[11px] uppercase tracking-[0.24em] text-fog">Ventana</span>
              <select
                name="window"
                defaultValue={String(windowHours)}
                className="w-full rounded-2xl border border-line/70 bg-panel px-4 py-3 text-sm text-ink"
              >
                {WINDOW_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-2">
              <span className="font-mono text-[11px] uppercase tracking-[0.24em] text-fog">Evento</span>
              <input
                name="event"
                defaultValue={filters.event ?? ""}
                placeholder="admin_auth.verify_code"
                className="w-full rounded-2xl border border-line/70 bg-panel px-4 py-3 text-sm text-ink placeholder:text-fog"
              />
            </label>

            <label className="space-y-2">
              <span className="font-mono text-[11px] uppercase tracking-[0.24em] text-fog">Ruta</span>
              <input
                name="path"
                defaultValue={filters.pathContains ?? ""}
                placeholder="/api/v1/auth"
                className="w-full rounded-2xl border border-line/70 bg-panel px-4 py-3 text-sm text-ink placeholder:text-fog"
              />
            </label>

            <label className="space-y-2">
              <span className="font-mono text-[11px] uppercase tracking-[0.24em] text-fog">IP</span>
              <input
                name="ip"
                defaultValue={filters.clientIp ?? ""}
                placeholder="172.68."
                className="w-full rounded-2xl border border-line/70 bg-panel px-4 py-3 text-sm text-ink placeholder:text-fog"
              />
            </label>

            <div className="flex items-end">
              <button
                type="submit"
                className="w-full rounded-2xl border border-signal/40 bg-signal/10 px-4 py-3 text-sm font-semibold text-signal shadow-signal transition hover:bg-signal/16"
              >
                Actualizar
              </button>
            </div>
          </form>
        </section>

        <section className="mt-6 grid gap-4 lg:grid-cols-4">
          <div className="panel-shell rounded-[1.75rem] p-5">
            <p className="font-mono text-[11px] uppercase tracking-[0.24em] text-fog">Denegados</p>
            <p className="mt-4 text-4xl font-semibold tracking-[-0.04em] text-ink">{summary.denied_events}</p>
            <p className="mt-2 text-sm text-fog">Eventos con resultado `denied` en la ventana activa.</p>
          </div>
          <div className="panel-shell rounded-[1.75rem] p-5">
            <p className="font-mono text-[11px] uppercase tracking-[0.24em] text-fog">Rate limited</p>
            <p className="mt-4 text-4xl font-semibold tracking-[-0.04em] text-ink">{summary.rate_limited_events}</p>
            <p className="mt-2 text-sm text-fog">Golpes recortados por control de abuso.</p>
          </div>
          <div className="panel-shell rounded-[1.75rem] p-5">
            <p className="font-mono text-[11px] uppercase tracking-[0.24em] text-fog">Top evento</p>
            <p className="mt-4 truncate text-lg font-semibold text-ink">{summary.top_events[0]?.value ?? "Sin datos"}</p>
            <p className="mt-2 font-mono text-sm text-cyan">{summary.top_events[0]?.count ?? 0} ocurrencias</p>
          </div>
          <div className="panel-shell rounded-[1.75rem] p-5">
            <p className="font-mono text-[11px] uppercase tracking-[0.24em] text-fog">Top IP</p>
            <p className="mt-4 truncate text-lg font-semibold text-ink">{summary.top_ips[0]?.value ?? "Sin datos"}</p>
            <p className="mt-2 font-mono text-sm text-ember">{summary.top_ips[0]?.count ?? 0} impactos</p>
          </div>
        </section>

        <section className="mt-6 grid gap-4 xl:grid-cols-3">
          <MiniList title="Top rutas" items={summary.top_paths} />
          <MiniList title="Top IPs" items={summary.top_ips} />
          <MiniList title="Top eventos" items={summary.top_events} />
        </section>

        <section className="panel-shell mt-6 rounded-[2rem] p-5 sm:p-6">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <p className="font-mono text-[11px] uppercase tracking-[0.28em] text-fog">Recent events</p>
              <h2 className="mt-2 text-2xl font-semibold tracking-[-0.03em] text-ink">
                Últimos {events.items.length} eventos
              </h2>
            </div>
            <p className="font-mono text-xs text-fog">{events.total} coinciden con los filtros</p>
          </div>

          <div className="mt-5 overflow-hidden rounded-[1.5rem] border border-line/70">
            <div className="grid grid-cols-[1.1fr_1fr_1fr_1fr] gap-3 bg-white/[0.04] px-4 py-3 font-mono text-[11px] uppercase tracking-[0.2em] text-fog">
              <span>Evento</span>
              <span>Ruta / Método</span>
              <span>Origen</span>
              <span>Resultado</span>
            </div>
            <div className="divide-y divide-line/60">
              {events.items.length === 0 ? (
                <div className="px-4 py-8 text-sm text-fog">No hay eventos para esta combinación de filtros.</div>
              ) : (
                events.items.map((item) => (
                  <article key={item.id} className="grid gap-4 px-4 py-4 lg:grid-cols-[1.1fr_1fr_1fr_1fr]">
                    <div>
                      <p className="text-sm font-semibold text-ink">{item.event}</p>
                      <p className="mt-1 font-mono text-xs text-fog">{new Date(item.timestamp).toLocaleString("es-ES")}</p>
                    </div>
                    <div>
                      <p className="text-sm text-ink">{item.path ?? "Sin ruta"}</p>
                      <p className="mt-1 font-mono text-xs text-fog">{item.method ?? "—"}</p>
                    </div>
                    <div>
                      <p className="text-sm text-ink">{item.client_ip ?? "Sin IP"}</p>
                      <p className="mt-1 truncate text-xs text-fog">{item.user_agent ?? item.source}</p>
                    </div>
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className={`text-sm font-semibold ${item.outcome === "denied" || item.outcome === "rate_limited" ? "text-ember" : "text-signal"}`}>
                          {item.outcome}
                        </p>
                        <p className="mt-1 font-mono text-xs text-fog">{item.email ?? "sin email"}</p>
                      </div>
                      {item.perimeter_gate ? (
                        <span className="rounded-full border border-cyan/40 bg-cyan/10 px-2 py-1 font-mono text-[10px] uppercase tracking-[0.18em] text-cyan">
                          gate
                        </span>
                      ) : null}
                    </div>
                  </article>
                ))
              )}
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
