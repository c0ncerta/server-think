"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useState } from "react";
import type { Dispatch, SetStateAction } from "react";

import type { BookmakerKey, CompetitionCode } from "@shared/types";
import { BookmakerBrand } from "@/components/branding/BookmakerBrand";
import { LiquidActivePill } from "@/components/ui/LiquidActivePill";
import { ChevronLeftIcon, ChevronRightIcon, SettingsIcon } from "@/components/icons";
import { BOOKMAKERS, COMPETITIONS } from "@/lib/constants";

const COMP_LOGO_MAP: Record<string, string> = {
  WC: "/logos/world-cup.svg",
  PD: "/logos/laliga.png",
  CL: "/logos/champions-league.svg",
  EPL: "/logos/premier-league.png",
};

const MOBILE_RAIL_SPRING = { type: "spring", stiffness: 360, damping: 30 } as const;
const MOBILE_RAIL_CONTENT_SPRING = { type: "spring", stiffness: 240, damping: 26, mass: 0.78 } as const;
// No animated `filter: blur()` — it forces an offscreen re-render each frame
// and makes switching options in the calendar/analysis menu janky. Keep
// opacity + transform, which the compositor handles cheaply.
const MOBILE_RAIL_CONTENT_ENTER = { opacity: 0, y: 7, scale: 0.98 };
const MOBILE_RAIL_CONTENT_CENTER = { opacity: 1, y: 0, scale: 1 };
const MOBILE_RAIL_CONTENT_EXIT = { opacity: 0, y: -7, scale: 0.985 };

function compactMonthLabel(date: Date) {
  return `${date.toLocaleDateString("es-ES", { month: "short" }).replace(".", "").toUpperCase()} ${date.getFullYear()}`;
}

type CalendarMobileAccessoryProps = {
  competition: CompetitionCode;
  setCompetition: (value: CompetitionCode) => void;
  current: Date;
  setCurrent: Dispatch<SetStateAction<Date>>;
  setHasSnapped: (value: boolean) => void;
};

export function CalendarMobileAccessory({
  competition,
  setCompetition,
  current,
  setCurrent,
  setHasSnapped,
}: CalendarMobileAccessoryProps) {
  const [mode, setMode] = useState<"liga" | "mes">("mes");

  return (
    <motion.div
      layout
      transition={MOBILE_RAIL_SPRING}
      className="mobile-rail"
      data-testid="calendar-mobile-accessory"
    >
      <div className="mobile-rail-group shrink-0" role="tablist" aria-label="Modo calendario">
        <button
          type="button"
          onClick={() => setMode("liga")}
          className="mobile-rail-segment min-w-[3rem]"
          data-active={mode === "liga"}
        >
          {mode === "liga" ? <LiquidActivePill layoutId="calendar-mobile-mode-pill" /> : null}
          Liga
        </button>
        <button
          type="button"
          onClick={() => setMode("mes")}
          className="mobile-rail-segment min-w-[3rem]"
          data-active={mode === "mes"}
        >
          {mode === "mes" ? <LiquidActivePill layoutId="calendar-mobile-mode-pill" /> : null}
          Mes
        </button>
      </div>

      <span className="mobile-rail-divider" aria-hidden="true" />

      <AnimatePresence mode="wait" initial={false}>
        {mode === "liga" ? (
          <motion.div
            key="calendar-leagues"
            layout
            initial={MOBILE_RAIL_CONTENT_ENTER}
            animate={MOBILE_RAIL_CONTENT_CENTER}
            exit={MOBILE_RAIL_CONTENT_EXIT}
            transition={MOBILE_RAIL_CONTENT_SPRING}
            className="mobile-rail-content"
          >
            {COMPETITIONS.map((item) => (
              <button
                key={item.code}
                type="button"
                onClick={() => setCompetition(item.code)}
                className="mobile-rail-choice"
                data-active={competition === item.code}
                aria-label={item.label}
              >
                {competition === item.code ? <LiquidActivePill layoutId="calendar-mobile-competition-pill" /> : null}
                {COMP_LOGO_MAP[item.code] ? (
                  <img
                    src={COMP_LOGO_MAP[item.code]}
                    alt={item.label}
                    className={`h-[1.125rem] w-[1.125rem] object-contain opacity-90 ${item.code === "WC" ? "" : "brightness-0 invert"}`}
                  />
                ) : (
                  <span className="text-[11px] font-semibold tracking-[0.08em] text-slate-200">
                    {item.code}
                  </span>
                )}
              </button>
            ))}
          </motion.div>
        ) : (
          <motion.div
            key="calendar-month"
            layout
            initial={MOBILE_RAIL_CONTENT_ENTER}
            animate={MOBILE_RAIL_CONTENT_CENTER}
            exit={MOBILE_RAIL_CONTENT_EXIT}
            transition={MOBILE_RAIL_CONTENT_SPRING}
            className="mobile-rail-content justify-between"
          >
            <button
              type="button"
              onClick={() => {
                setCurrent((prev) => new Date(prev.getFullYear(), prev.getMonth() - 1, 1));
                setHasSnapped(false);
              }}
              className="mobile-rail-icon"
              aria-label="Mes anterior"
            >
              <ChevronLeftIcon size={14} />
            </button>
            <div className="mobile-rail-center" data-testid="calendar-month-label">
              {compactMonthLabel(current)}
            </div>
            <button
              type="button"
              onClick={() => {
                setCurrent((prev) => new Date(prev.getFullYear(), prev.getMonth() + 1, 1));
                setHasSnapped(false);
              }}
              className="mobile-rail-icon"
              aria-label="Mes siguiente"
            >
              <ChevronRightIcon size={14} />
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
}

type MatchAnalysisMobileAccessoryProps = {
  competition: CompetitionCode;
  setCompetition: (value: CompetitionCode) => void;
  bookmaker: BookmakerKey;
  setBookmaker: (value: BookmakerKey) => void;
  showFilters: boolean;
  setShowFilters: (value: boolean) => void;
  activeFilterCount: number;
};

export function MatchAnalysisMobileAccessory({
  competition,
  setCompetition,
  bookmaker,
  setBookmaker,
  showFilters,
  setShowFilters,
  activeFilterCount,
}: MatchAnalysisMobileAccessoryProps) {
  const [mode, setMode] = useState<"liga" | "casa">("liga");

  return (
    <motion.div
      layout
      transition={MOBILE_RAIL_SPRING}
      className="mobile-rail"
      data-testid="match-analysis-mobile-accessory"
    >
      <div className="mobile-rail-group shrink-0" role="tablist" aria-label="Modo análisis">
        <button
          type="button"
          onClick={() => setMode("liga")}
          className="mobile-rail-segment min-w-[3.05rem]"
          data-active={mode === "liga"}
        >
          {mode === "liga" ? <LiquidActivePill layoutId="analysis-mobile-mode-pill" /> : null}
          Liga
        </button>
        <button
          type="button"
          onClick={() => setMode("casa")}
          className="mobile-rail-segment min-w-[3.05rem]"
          data-active={mode === "casa"}
        >
          {mode === "casa" ? <LiquidActivePill layoutId="analysis-mobile-mode-pill" /> : null}
          Casa
        </button>
      </div>

      <span className="mobile-rail-divider" aria-hidden="true" />

      <AnimatePresence mode="wait" initial={false}>
        {mode === "liga" ? (
          <motion.div
            key="analysis-leagues"
            layout
            initial={MOBILE_RAIL_CONTENT_ENTER}
            animate={MOBILE_RAIL_CONTENT_CENTER}
            exit={MOBILE_RAIL_CONTENT_EXIT}
            transition={MOBILE_RAIL_CONTENT_SPRING}
            className="mobile-rail-content"
          >
            {COMPETITIONS.map((item) => (
              <button
                key={item.code}
                type="button"
                onClick={() => setCompetition(item.code)}
                className="mobile-rail-choice"
                data-active={competition === item.code}
                aria-label={item.label}
              >
                {competition === item.code ? <LiquidActivePill layoutId="analysis-mobile-competition-pill" /> : null}
                {COMP_LOGO_MAP[item.code] ? (
                  <img
                    src={COMP_LOGO_MAP[item.code]}
                    alt={item.label}
                    className={`h-[1.125rem] w-[1.125rem] object-contain opacity-90 ${item.code === "WC" ? "" : "brightness-0 invert"}`}
                  />
                ) : (
                  <span className="text-[11px] font-semibold tracking-[0.08em] text-slate-200">
                    {item.code}
                  </span>
                )}
              </button>
            ))}
          </motion.div>
        ) : (
          <motion.div
            key="analysis-bookmakers"
            layout
            initial={MOBILE_RAIL_CONTENT_ENTER}
            animate={MOBILE_RAIL_CONTENT_CENTER}
            exit={MOBILE_RAIL_CONTENT_EXIT}
            transition={MOBILE_RAIL_CONTENT_SPRING}
            className="mobile-rail-content"
          >
            {BOOKMAKERS.map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() => setBookmaker(item.key)}
                className="mobile-rail-brand"
                data-active={bookmaker === item.key}
                aria-label={item.label}
              >
                {bookmaker === item.key ? <LiquidActivePill layoutId="analysis-mobile-bookmaker-pill" /> : null}
                <BookmakerBrand bookmakerKey={item.key} size="compact" active={bookmaker === item.key} />
              </button>
            ))}
          </motion.div>
        )}
      </AnimatePresence>

      <span className="mobile-rail-divider" aria-hidden="true" />

      <button
        type="button"
        onClick={() => setShowFilters(!showFilters)}
        className="mobile-rail-icon relative shrink-0"
        data-active={showFilters || activeFilterCount > 0}
        aria-label="Filtros"
      >
        <SettingsIcon size={14} />
        {activeFilterCount > 0 ? (
          <span className="absolute -right-0.5 -top-0.5 inline-flex min-w-[1rem] items-center justify-center rounded-full bg-accent px-1 py-0.5 text-[9px] font-bold leading-none text-black">
            {activeFilterCount}
          </span>
        ) : null}
      </button>
    </motion.div>
  );
}
