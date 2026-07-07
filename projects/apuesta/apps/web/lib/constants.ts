import type { BookmakerKey, CompetitionCode, MarketKey } from "@shared/types";

export type BookmakerRenderMode = "logo-only" | "icon-plus-label" | "logo-plus-label";

export interface BookmakerMeta {
  key: BookmakerKey;
  label: string;
  logoSrc: string | null;
  renderMode: BookmakerRenderMode;
}

export const COMPETITION_ORDER: CompetitionCode[] = ["WC", "PD", "EPL", "CL"];

const COMPETITION_LABEL_BY_CODE: Record<CompetitionCode, string> = {
  WC: "Mundial 2026",
  PD: "LaLiga",
  EPL: "Premier League",
  CL: "Champions League",
};

export const COMPETITIONS: { code: CompetitionCode; label: string }[] = COMPETITION_ORDER.map((code) => ({
  code,
  label: COMPETITION_LABEL_BY_CODE[code],
}));

export function compareCompetitionCodes(left: string, right: string): number {
  const leftIndex = COMPETITION_ORDER.indexOf(left as CompetitionCode);
  const rightIndex = COMPETITION_ORDER.indexOf(right as CompetitionCode);
  const safeLeftIndex = leftIndex === -1 ? Number.MAX_SAFE_INTEGER : leftIndex;
  const safeRightIndex = rightIndex === -1 ? Number.MAX_SAFE_INTEGER : rightIndex;
  if (safeLeftIndex !== safeRightIndex) {
    return safeLeftIndex - safeRightIndex;
  }
  return left.localeCompare(right);
}

export function sortCompetitionCodes<T extends string>(codes: readonly T[]): T[] {
  return [...codes].sort((left, right) => compareCompetitionCodes(left, right));
}

export function formatCompetitionCodes(codes: readonly string[], separator = ", "): string {
  const ordered = sortCompetitionCodes(codes);
  return ordered.join(separator);
}

export const DEFAULT_BOOKMAKER: BookmakerKey = "stake";

export const BOOKMAKERS: BookmakerMeta[] = [
  { key: "betfair", label: "Betfair", logoSrc: "/logos/betfair.svg", renderMode: "icon-plus-label" },
  { key: "stake", label: "Stake", logoSrc: "/logos/stake-wordmark-white.svg", renderMode: "logo-only" },
  { key: "winamax_es", label: "Winamax.es (manual)", logoSrc: "/logos/winamax-es.svg", renderMode: "logo-only" },
];

export function isBookmakerKey(value: string | null | undefined): value is BookmakerKey {
  return BOOKMAKERS.some((item) => item.key === value);
}

export function getBookmakerMeta(bookmaker: BookmakerKey | string | null | undefined): BookmakerMeta | null {
  if (!bookmaker || !isBookmakerKey(bookmaker)) return null;
  return BOOKMAKERS.find((item) => item.key === bookmaker) ?? null;
}

export function getBookmakerLabel(bookmaker: BookmakerKey | string | null | undefined): string | null {
  return getBookmakerMeta(bookmaker)?.label ?? bookmaker ?? null;
}

export const MARKETS: { key: MarketKey; label: string }[] = [
  { key: "OU_0_5", label: "Over/Under 0.5" },
  { key: "OU_1_5", label: "Over/Under 1.5" },
  { key: "OU_2_5", label: "Over/Under 2.5" },
  { key: "OU_3_5", label: "Over/Under 3.5" },
  { key: "OU_4_5", label: "Over/Under 4.5" },
  { key: "MATCH_RESULT", label: "1X2 Resultado" },
  { key: "BTTS", label: "Ambos Marcan" },
];

export const ALL_DISPLAY_MARKETS: { key: string; label: string }[] = [
  ...MARKETS,
  { key: "DOUBLE_CHANCE", label: "Doble Oportunidad" },
];
