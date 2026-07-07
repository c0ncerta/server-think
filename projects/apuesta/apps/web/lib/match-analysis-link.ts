import type { CompetitionCode } from "@shared/types";

function toDateOnly(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return new Date().toISOString().slice(0, 10);
  }
  return date.toISOString().slice(0, 10);
}

export function buildMatchAnalysisHref(params: {
  competition: CompetitionCode | string;
  kickoffUtc: string;
  matchId: number;
  market: string;
  selection: string;
  bookmaker?: string;
}): string {
  const qs = new URLSearchParams({
    competition: params.competition,
    from: toDateOnly(params.kickoffUtc),
    to: toDateOnly(params.kickoffUtc),
    match_id: String(params.matchId),
    market: params.market,
    selection: params.selection,
  });
  if (params.bookmaker) {
    qs.set("bookmaker", params.bookmaker);
  }
  return `/match-analysis?${qs.toString()}`;
}
