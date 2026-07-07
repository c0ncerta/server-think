"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { signOut } from "next-auth/react";
import type { CSSProperties, ReactNode } from "react";

import { ErrorBoundary } from "@/components/ErrorBoundary";
import { useBetSlip } from "@/lib/bet-slip-store";
import { useAdminSession } from "@/lib/admin-session";
import { Button } from "@/components/ui/Button";
import { LiquidActivePill } from "@/components/ui/LiquidActivePill";
import {
  HomeIcon,
  CalendarIcon,
  ChartIcon,
  TournamentIcon,
  EditIcon,
  ShieldIcon,
  BugIcon,
  ActivityIcon,
  HistoryIcon,
  TicketIcon,
  MenuIcon,
  XIcon,
  SettingsIcon,
} from "@/components/icons";
import { BetSlipPanel } from "@/components/BetSlip";

/* ── Nav config ──────────────────────────────────────── */

type NavItem = {
  href: string;
  label: string;
  icon: (props: { size?: number; className?: string }) => JSX.Element;
};

type NavGroup = {
  label: string;
  items: NavItem[];
};

const PUBLIC_NAV_GROUPS: NavGroup[] = [
  {
    label: "MVP Público",
    items: [
      { href: "/dashboard", label: "Dashboard", icon: HomeIcon },
      { href: "/tournaments", label: "Torneos", icon: TournamentIcon },
      { href: "/calendar", label: "Calendario", icon: CalendarIcon },
      { href: "/match-analysis", label: "Análisis Mercado", icon: ChartIcon },
      { href: "/bet-slip", label: "Bet Slip", icon: TicketIcon },
    ],
  },
];

const ADMIN_NAV_GROUPS: NavGroup[] = [
  {
    label: "Admin",
    items: [
      { href: "/ajustes", label: "Ajustes", icon: SettingsIcon },
      { href: "/odds-manual", label: "Winamax Manual", icon: EditIcon },
      { href: "/pipeline-verification", label: "Pipeline", icon: ShieldIcon },
      { href: "/odds-mapping-debug", label: "Debug Odds", icon: BugIcon },
      { href: "/ingest-observability", label: "Observabilidad", icon: ActivityIcon },
      { href: "/evaluation-reports", label: "Evaluación", icon: HistoryIcon },
    ],
  },
];
// The mobile bottom navbar is now the canonical mobile navigation.
const MOBILE_NAVBAR_V2_ENABLED = true;
const ADMIN_ENTRY_PATH = "/admin-gate";
const CONTEXTUAL_MOBILE_ROUTES = new Set(["/calendar", "/match-analysis"]);
const DOCK_SPRING = { type: "spring", stiffness: 280, damping: 34, mass: 1.02 } as const;

function linkPrefetchForHref(href: string): false | undefined {
  return href === ADMIN_ENTRY_PATH ? false : undefined;
}

function currentPageLabel(pathname: string, links: Array<{ href: string; label: string }>): string {
  const item = links.find((l) => l.href === pathname);
  return item?.label ?? "Apuesta Pro";
}

type MobileChromeContextValue = {
  setBottomAccessory: (node: ReactNode | null) => void;
};

const MobileChromeContext = createContext<MobileChromeContextValue>({
  setBottomAccessory: () => undefined,
});

export function useMobileChrome() {
  return useContext(MobileChromeContext);
}

/* ── Live clock ──────────────────────────────────────── */

function LiveClock() {
  const [now, setNow] = useState<Date | null>(null);

  useEffect(() => {
    let intervalId: ReturnType<typeof setInterval> | null = null;
    let timeoutId: ReturnType<typeof setTimeout> | null = null;

    function updateNow() {
      setNow(new Date());
    }

    function startMinuteLoop() {
      updateNow();
      const current = new Date();
      const delay = Math.max(
        250,
        (60 - current.getSeconds()) * 1000 - current.getMilliseconds(),
      );

      timeoutId = setTimeout(() => {
        updateNow();
        intervalId = setInterval(updateNow, 60_000);
      }, delay);
    }

    startMinuteLoop();

    return () => {
      if (timeoutId) clearTimeout(timeoutId);
      if (intervalId) clearInterval(intervalId);
    };
  }, []);

  if (!now) {
    return <span className="hidden text-xs font-mono text-text-muted sm:inline tabular-nums">--:--</span>;
  }

  const timeLabel = now.toLocaleTimeString("es-ES", {
    hour: "2-digit",
    minute: "2-digit",
  });
  const dateLabel = now.toLocaleDateString("es-ES", {
    weekday: "short",
    day: "2-digit",
    month: "short",
  }).replace(".", "");
  const fullLabel = now.toLocaleString("es-ES", {
    weekday: "long",
    day: "2-digit",
    month: "long",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  });

  return (
    <time
      dateTime={now.toISOString()}
      title={fullLabel}
      className="hidden items-center gap-2 text-xs text-text-muted sm:inline-flex"
    >
      <span className="chrome-badge px-2 py-1 font-medium text-text-dim">
        {dateLabel}
      </span>
      <span className="font-mono tabular-nums text-text-secondary">{timeLabel}</span>
    </time>
  );
}

/* ── Component ───────────────────────────────────────── */

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { session, isAdmin } = useAdminSession();
  const { items: betSlipItems } = useBetSlip();
  const mobileNavbarV2 = MOBILE_NAVBAR_V2_ENABLED;
  const navGroups = isAdmin ? [...PUBLIC_NAV_GROUPS, ...ADMIN_NAV_GROUPS] : PUBLIC_NAV_GROUPS;
  const allLinks = navGroups.flatMap((group) => group.items);
  const tournamentRouteActive = pathname === "/tournaments";

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [betSlipOpen, setBetSlipOpen] = useState(false);
  const [bottomAccessory, setBottomAccessory] = useState<ReactNode | null>(null);

  const closeSidebar = useCallback(() => setSidebarOpen(false), []);

  useEffect(() => {
    setSidebarOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!CONTEXTUAL_MOBILE_ROUTES.has(pathname)) {
      setBottomAccessory(null);
    }
  }, [pathname]);

  useEffect(() => {
    if (!sidebarOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setSidebarOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [sidebarOpen]);

  const pageLabel = currentPageLabel(pathname, allLinks);
  const showContextualBottomDock = mobileNavbarV2 && CONTEXTUAL_MOBILE_ROUTES.has(pathname);
  const sidebarStyle = {
    paddingTop: "env(safe-area-inset-top)",
    paddingBottom: "env(safe-area-inset-bottom)",
  };
  const headerStyle = mobileNavbarV2
    ? {
        paddingTop: "calc(0.45rem + env(safe-area-inset-top))",
        paddingBottom: "0.65rem",
      }
    : {};
  const stageStyle = tournamentRouteActive
    ? ({
        "--color-accent": "255 196 64",
        "--color-accent-hover": "232 171 42",
        "--surface-content": "rgb(42 29 9 / 0.88)",
        "--surface-elevated": "rgb(51 36 12 / 0.92)",
        "--scroll-edge-hard": "linear-gradient(180deg, rgb(30 22 9 / 0.96), rgb(19 15 9 / 0.8))",
      } as CSSProperties)
    : undefined;
  const mobileBottomNavItems = [
    { href: "/dashboard", label: "Inicio", icon: HomeIcon },
    { href: "/tournaments", label: "Torneos", icon: TournamentIcon },
    { href: "/calendar", label: "Fechas", icon: CalendarIcon },
    { href: "/match-analysis", label: "Análisis", icon: ChartIcon },
    isAdmin
      ? { href: "/odds-manual", label: "Acceso", icon: EditIcon }
      : { href: ADMIN_ENTRY_PATH, label: "Acceso", icon: ShieldIcon },
    { href: "/bet-slip", label: "Slip", icon: TicketIcon },
  ];

  return (
    <div
      className={`app-stage min-h-app bg-surface text-text-primary ${tournamentRouteActive ? "tournament-stage" : ""}`}
      style={stageStyle}
    >
      <div className="app-ambient" aria-hidden="true">
        <div className="ambient-orb ambient-orb-primary" />
        <div className="ambient-orb ambient-orb-secondary" />
        <div className="ambient-orb ambient-orb-tertiary" />
        <div className="ambient-vignette" />
      </div>

      {/* Mobile backdrop */}
      {sidebarOpen ? (
        <div
          className="fixed inset-0 z-40 bg-[var(--scrim-soft)] backdrop-blur-md lg:hidden"
          onClick={closeSidebar}
        />
      ) : null}

      <div className="relative z-10 mx-auto grid min-h-app max-w-[1600px] grid-cols-1 lg:grid-cols-[280px_minmax(0,1fr)] lg:gap-6 lg:px-6 lg:py-6">
        {/* ── Sidebar ──────────────────────────────── */}
        <aside
          id="mobile-nav-drawer"
          className={`glass-regular-strong fixed inset-y-0 left-0 z-50 transition-transform lg:sticky lg:top-6 lg:h-[calc(100vh-3rem)] lg:w-[280px] lg:max-w-none lg:translate-x-0 lg:rounded-[2rem] ${mobileNavbarV2
            ? "w-[82vw] max-w-[336px] duration-300 ease-out"
            : "w-[280px] duration-300"
            } ${sidebarOpen ? "translate-x-0" : "-translate-x-full"
            }`}
          style={sidebarStyle}
        >
          <div className="flex h-full flex-col">
            {/* Logo */}
            <div className={`flex items-center justify-between ${mobileNavbarV2 ? "px-4 py-4" : "px-5 py-5"}`}>
              <div className={`flex items-center ${mobileNavbarV2 ? "gap-2" : "gap-2.5"}`}>
                <div className={`flex items-center justify-center rounded-[1.05rem] bg-white/[0.08] ring-1 ring-white/10 ${mobileNavbarV2 ? "h-9 w-9" : "h-8 w-8"}`}>
                  <span className="text-base">⚽</span>
                </div>
                <div>
                  <h1 className={`font-semibold tracking-tight ${mobileNavbarV2 ? "text-[15px]" : "text-base"}`}>
                    <span className="text-gradient-accent">Apuesta</span>{" "}
                    <span className="text-text-primary">Pro</span>
                  </h1>
                  <p className={`text-text-dim ${mobileNavbarV2 ? "text-[10px]" : "text-[11px]"}`}>Value betting operacional</p>
                </div>
              </div>
              <button
                type="button"
                onClick={closeSidebar}
                className={`text-text-muted transition-colors hover:text-text-primary lg:hidden ${mobileNavbarV2
                  ? "glass-regular flex h-9 w-9 items-center justify-center rounded-[1rem]"
                  : "glass-regular rounded-full p-1"
                  }`}
              >
                <XIcon size={18} />
              </button>
            </div>

            {/* Nav groups */}
            <nav className="flex-1 overflow-y-auto px-3 pb-4">
              {navGroups.map((group, gi) => {
                const isPublicGroup = group.label === "MVP Público";
                return (
                 <div key={group.label} className={`${gi > 0 ? "mt-5" : (gi === 0 && !isPublicGroup ? "mt-2" : "")} ${mobileNavbarV2 && isPublicGroup ? "hidden lg:block" : ""}`}>
                  <p className={`mb-2 px-2 font-semibold uppercase tracking-[0.18em] text-text-dim ${mobileNavbarV2 ? "text-[10px]" : "text-[11px]"}`}>
                    {group.label}
                  </p>
                  <div className="flex flex-col gap-1">
                    {group.items.map((item) => {
                      const active = pathname === item.href;
                      const IconComp = item.icon;
                      return (
                        <Link
                          key={item.href}
                          href={item.href}
                          prefetch={linkPrefetchForHref(item.href)}
                          onClick={closeSidebar}
                          className={`group relative flex items-center gap-3 overflow-visible rounded-[1.1rem] px-3 transition-colors duration-200 ${mobileNavbarV2 ? "py-[0.72rem] text-[13px]" : "py-2.5 text-[13px]"} ${active
                              ? "text-text-primary"
                              : "text-text-secondary hover:bg-white/[0.05] hover:text-text-primary"
                            }`}
                        >
                          {active ? <LiquidActivePill layoutId={`sidebar-nav-pill-${group.label}`} plain /> : null}
                          <IconComp
                            size={18}
                            className={`relative z-[1] transition-colors ${active ? "text-accent" : "text-text-muted group-hover:text-text-secondary"}`}
                          />
                          <span className="relative z-[1]">{item.label}</span>
                          {item.href === "/bet-slip" && isAdmin && betSlipItems.length > 0 ? (
                            <span className="relative z-[1] ml-auto flex h-5 min-w-[20px] items-center justify-center rounded-full bg-accent px-1 text-[11px] font-bold text-[#071207]">
                              {betSlipItems.length}
                            </span>
                          ) : null}
                        </Link>
                      );
                    })}
                  </div>
                </div>
                );
              })}
            </nav>

            {/* Sidebar footer */}
            <div className={`border-t border-white/10 px-4 ${mobileNavbarV2 ? "py-3.5" : "py-3"} space-y-2`}>
              <p className={`text-text-dim ${mobileNavbarV2 ? "text-[10px]" : "text-[11px]"}`}>
                football-data.org · odds-api.io
              </p>
              {isAdmin ? (
                <div className="flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate text-xs font-semibold text-text-primary">{session?.user?.email}</p>
                    <p className="text-[11px] text-text-dim">Acceso admin activo</p>
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => void signOut({ callbackUrl: "/dashboard" })}
                  >
                    Salir
                  </Button>
                </div>
              ) : (
                <Link href={ADMIN_ENTRY_PATH} prefetch={false} onClick={closeSidebar} className="inline-flex items-center gap-2 text-xs font-semibold text-accent hover:text-accent-hover">
                  <ShieldIcon size={14} />
                  Entrar al area privada
                </Link>
              )}
            </div>
          </div>
        </aside>

        {/* ── Main content ─────────────────────────── */}
        <div className="flex min-h-app flex-col">
          {/* Header */}
          <header
            className={`scroll-edge-hard sticky top-0 z-30 flex items-center border-b border-white/10 shadow-[inset_0_1px_0_rgba(255,255,255,0.03)] lg:rounded-[1.8rem] lg:border lg:px-6 ${mobileNavbarV2 ? "gap-2 px-3 py-2 sm:px-4" : "gap-3 px-4 py-3"}`}
            style={headerStyle}
          >
            {mobileNavbarV2 ? null : (
              <button
                type="button"
                onClick={() => setSidebarOpen(true)}
                aria-controls="mobile-nav-drawer"
                aria-expanded={sidebarOpen}
                className="glass-regular rounded-full p-1.5 text-text-muted transition-colors hover:text-text-primary lg:hidden"
                aria-label="Abrir menú"
              >
                <MenuIcon size={20} />
              </button>
            )}

            {/* Breadcrumb */}
            <div className={`flex min-w-0 items-center ${mobileNavbarV2 ? "flex-1 gap-1.5 text-[13px]" : "gap-3 text-sm"}`}>
              <span className="hidden rounded-full bg-white/[0.06] px-2 py-1 text-[11px] font-medium text-text-dim sm:inline-flex">Workspace</span>
              <span className="truncate font-semibold text-text-primary">{pageLabel}</span>
            </div>

            <div className={`ml-auto flex items-center ${mobileNavbarV2 ? "gap-1.5" : "gap-3"}`}>
              <LiveClock />

              {/* Settings Action Button (Mobile Only) */}
              {mobileNavbarV2 && (
                <>
                  <Link
                    href="/ajustes"
                    className="glass-regular flex h-10 w-10 items-center justify-center rounded-[1rem] text-text-muted hover:text-text-primary transition-colors lg:hidden"
                    aria-label="Ajustes"
                  >
                    <SettingsIcon size={18} />
                  </Link>
                  {isAdmin ? (
                    <button
                      type="button"
                      onClick={() => setBetSlipOpen(!betSlipOpen)}
                      className="glass-regular relative flex h-10 w-10 items-center justify-center rounded-[1rem] text-text-muted transition-colors hover:text-text-primary lg:hidden"
                      aria-label="Abrir slip rapido"
                    >
                      <TicketIcon size={18} />
                      {betSlipItems.length > 0 ? (
                        <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-accent text-[10px] font-bold text-[#071207] animate-scale-in">
                          {betSlipItems.length}
                        </span>
                      ) : null}
                    </button>
                  ) : null}
                </>
              )}

              {/* Bet slip toggle */}
              {isAdmin ? (
                <button
                  type="button"
                  onClick={() => setBetSlipOpen(!betSlipOpen)}
                  className={`relative text-text-muted transition-colors hover:text-text-primary ${mobileNavbarV2
                    ? "hidden lg:flex glass-regular h-10 w-10 items-center justify-center rounded-[1rem]"
                    : "glass-regular rounded-full p-2"
                    }`}
                  aria-label="Abrir bet slip"
                >
                  <TicketIcon size={18} />
                  {betSlipItems.length > 0 ? (
                    <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-accent text-[10px] font-bold text-[#071207] animate-scale-in">
                      {betSlipItems.length}
                    </span>
                  ) : null}
                </button>
              ) : null}

              {isAdmin ? null : (
                <Link
                  href={ADMIN_ENTRY_PATH}
                  prefetch={false}
                  className="hidden glass-regular h-8 items-center gap-1.5 rounded-full px-3 text-xs font-semibold text-text-secondary transition-colors hover:text-text-primary sm:inline-flex"
                >
                  <ShieldIcon size={14} />
                  Admin
                </Link>
              )}
            </div>
          </header>

          {/* Page content */}
          <main className={`app-main-shell flex-1 animate-fade-in px-4 py-5 lg:px-2 lg:py-6 ${mobileNavbarV2 ? "pb-32" : ""}`}>
            <MobileChromeContext.Provider value={{ setBottomAccessory }}>
              <ErrorBoundary>{children}</ErrorBoundary>
            </MobileChromeContext.Provider>
          </main>

          {mobileNavbarV2 ? (
            <nav
              className="pointer-events-none fixed inset-x-0 bottom-0 z-40 lg:hidden"
              style={{ paddingBottom: "calc(env(safe-area-inset-bottom) + 0.75rem)" }}
            >
              <div className="pointer-events-auto mx-auto w-[min(calc(100%-1rem),420px)] px-2">
                <div className="flex items-end gap-1.5 px-1 pb-1">
                  {/* ── Home bubble — always visible ── */}
                  <Link
                    href="/dashboard"
                    prefetch={linkPrefetchForHref("/dashboard")}
                    className="shrink-0"
                    aria-label="Volver a inicio"
                  >
                    <motion.span
                      layoutId="mobile-home-bubble-shell"
                      transition={DOCK_SPRING}
                      className={`mobile-dock-bubble-shell glass-regular-strong ${
                        pathname === "/dashboard"
                          ? "border-accent/22 shadow-[0_10px_20px_rgba(4,196,10,0.12)]"
                          : ""
                      }`}
                    >
                      <motion.span
                        layoutId="mobile-home-anchor"
                        transition={DOCK_SPRING}
                        className="mobile-dock-home-anchor"
                      >
                        <HomeIcon size={20} className="text-text-primary" />
                      </motion.span>
                    </motion.span>
                  </Link>

                  {/* ── Capsule — contextual or nav items ── */}
                  <motion.div
                    layout
                    layoutId="mobile-bottom-dock-shell"
                    transition={DOCK_SPRING}
                    className="mobile-dock-capsule-shell glass-regular-strong flex-1 min-w-0 overflow-hidden relative"
                  >
                    {/* Shimmer layer */}
                    <div
                      className="pointer-events-none absolute inset-0 rounded-[2.5rem]"
                      style={{
                        background: 'linear-gradient(105deg, transparent 30%, rgb(255 255 255 / 0.04) 50%, transparent 70%)',
                        backgroundSize: '200% 100%',
                        animation: 'shimmer 4s ease-in-out infinite',
                      }}
                    />
                    <AnimatePresence initial={false} mode="wait">
                      {showContextualBottomDock && bottomAccessory ? (
                        <motion.div
                          key="contextual-accessory"
                          initial={{ opacity: 0, x: 14, filter: "blur(5px)" }}
                          animate={{ opacity: 1, x: 0, filter: "blur(0px)" }}
                          exit={{ opacity: 0, x: -8, filter: "blur(3px)" }}
                          transition={{ duration: 0.24, ease: [0.2, 0.8, 0.2, 1] }}
                          className="relative z-10 flex h-full items-center justify-stretch px-1.5"
                        >
                          {bottomAccessory}
                        </motion.div>
                      ) : (
                        <motion.div
                          key="nav-items"
                          initial={{ opacity: 0, x: -8, filter: "blur(5px)" }}
                          animate={{ opacity: 1, x: 0, filter: "blur(0px)" }}
                          exit={{ opacity: 0, x: 8, filter: "blur(3px)" }}
                          transition={{ duration: 0.24, ease: [0.2, 0.8, 0.2, 1] }}
                          className="flex items-center justify-between gap-1 w-full px-1 relative z-10"
                        >
                          {mobileBottomNavItems.filter(item => item.href !== "/dashboard").map((item) => {
                            const active = pathname === item.href;
                            const IconComp = item.icon;

                            return (
                              <Link
                                key={item.href}
                                href={item.href}
                                prefetch={linkPrefetchForHref(item.href)}
                                className="group relative flex h-11 w-full flex-col items-center justify-center gap-[3px] rounded-full transition-all duration-200"
                              >
                                {active ? (
                                  <motion.span
                                    layoutId="mobile-nav-active-pill"
                                    transition={DOCK_SPRING}
                                    className="absolute inset-0 rounded-full bg-accent/[0.12] border border-accent/20"
                                  />
                                ) : null}
                                <span
                                  className={`relative z-10 flex items-center justify-center transition-all duration-200 ${
                                    active
                                      ? "text-accent drop-shadow-[0_1px_3px_rgba(4,196,10,0.35)]"
                                      : "text-slate-400 group-hover:text-slate-300"
                                  }`}
                                >
                                  <IconComp size={20} className={active ? "fill-accent/10" : "fill-transparent"} />
                                </span>
                                <span className={`relative z-10 text-[10px] tracking-wide ${active ? "text-accent font-bold drop-shadow-[0_0_4px_rgba(4,196,10,0.3)]" : "text-slate-500 font-medium group-hover:text-slate-300"}`}>{item.label}</span>
                              </Link>
                            );
                          })}
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </motion.div>
                </div>
              </div>
            </nav>
          ) : null}
        </div>
      </div>

      {/* ── Bet Slip Side Panel ────────────────── */}
      {isAdmin ? <BetSlipPanel open={betSlipOpen} onClose={() => setBetSlipOpen(false)} /> : null}
    </div>
  );
}
