import type { Confidence } from "@shared/types";

export const COMP_COLORS: Record<string, string> = {
  WC: "border-gold/45 bg-gold/14 text-gold",
  PD: "border-accent/35 bg-accent/12 text-accent",
  CL: "border-secondary/35 bg-secondary/12 text-secondary",
  EPL: "border-emerald-400/35 bg-emerald-400/12 text-emerald-300",
};

export const MARKET_LABELS: Record<string, string> = {
  OU_0_5: "O/U 0.5",
  OU_1_5: "O/U 1.5",
  OU_2_5: "O/U 2.5",
  OU_3_5: "O/U 3.5",
  OU_4_5: "O/U 4.5",
  MATCH_RESULT: "1X2",
  BTTS: "BTTS",
  DOUBLE_CHANCE: "Doble Oportunidad",
};

export const SELECTION_LABELS: Record<string, string> = {
  OVER: "Over",
  UNDER: "Under",
  HOME: "Local",
  DRAW: "Empate",
  AWAY: "Visitante",
  YES: "Sí",
  NO: "No",
  HOME_DRAW: "1X",
  DRAW_AWAY: "X2",
  HOME_AWAY: "12",
};

export const CONFIDENCE_MAP: Record<Confidence, "success" | "warning" | "neutral"> = {
  HIGH: "success",
  MEDIUM: "warning",
  LOW: "neutral",
};

export function shortTeamName(name: string): string {
  return name
    .replace(/\bCF\b|\bFC\b|\bCD\b|\bRC\b|\bSK\b|\bAC\b/gi, "")
    .replace(/^Club\s+/i, "")
    .replace(/\s+de\s+/gi, " ")
    .trim()
    .split(" ")
    .slice(0, 2)
    .join(" ");
}

export function toTitleCase(str: string): string {
  return str.toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());
}
