"use client";

import type { CalendarItem } from "@shared/types";
import { Modal } from "@/components/ui/Modal";
import { COMP_COLORS, shortTeamName } from "@/lib/format";
import { resolveTeamLogo } from "@/lib/team-logos";

interface DayModalProps {
  open: boolean;
  onClose: () => void;
  date: string;
  matches: CalendarItem[];
  onSelectMatch: (match: CalendarItem) => void;
}

export function DayModal({ open, onClose, date, matches, onSelectMatch }: DayModalProps) {
  const d = new Date(date);
  const title = d.toLocaleDateString("es-ES", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });

  return (
    <Modal open={open} onClose={onClose} title={title} maxWidth="max-w-md">
      <div className="flex flex-col gap-2 max-h-[60vh] overflow-y-auto -mx-1 px-1">
        {matches.length === 0 ? (
          <p className="py-8 text-center text-sm text-slate-500">Sin partidos este día</p>
        ) : (
          matches.map((match) => {
            const kickoff = new Date(match.kickoff_utc);
            const time = kickoff.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
            const isFinished = match.status === "FINISHED";
            const homeLogo = resolveTeamLogo(match.home_team, match.home_crest, match.competition);
            const awayLogo = resolveTeamLogo(match.away_team, match.away_crest, match.competition);

            return (
              <button
                key={match.match_id}
                type="button"
                onClick={() => onSelectMatch(match)}
                className="surface-content flex items-center gap-3 rounded-[1.2rem] p-3 text-left transition-colors duration-200 hover:border-white/16 hover:bg-white/[0.05]"
              >
                <div className="flex items-center gap-2 min-w-0 flex-1">
                  {homeLogo ? (
                    <img src={homeLogo} alt="" className="h-5 w-5 shrink-0 object-contain" />
                  ) : (
                    <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-white/10 text-[10px] font-bold">
                      {match.home_team.charAt(0)}
                    </span>
                  )}
                  <span className="text-sm font-medium text-slate-200 truncate">
                    {shortTeamName(match.home_team)}
                  </span>
                </div>

                <div className="shrink-0 text-center min-w-[48px]">
                  {isFinished ? (
                    <span className="text-sm font-bold text-white">{match.home_goals} - {match.away_goals}</span>
                  ) : (
                    <span className="text-xs text-slate-400">{time}</span>
                  )}
                </div>

                <div className="flex items-center gap-2 min-w-0 flex-1 justify-end">
                  <span className="text-sm font-medium text-slate-200 truncate text-right">
                    {shortTeamName(match.away_team)}
                  </span>
                  {awayLogo ? (
                    <img src={awayLogo} alt="" className="h-5 w-5 shrink-0 object-contain" />
                  ) : (
                    <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-white/10 text-[10px] font-bold">
                      {match.away_team.charAt(0)}
                    </span>
                  )}
                </div>

                <span className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-bold ${COMP_COLORS[match.competition] ?? "border-slate-500/40 bg-slate-500/15 text-slate-400"}`}>
                  {match.competition}
                </span>
              </button>
            );
          })
        )}
      </div>
    </Modal>
  );
}
