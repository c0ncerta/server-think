import type { CompetitionCode } from "@shared/types";

const WORLD_CUP_TEAM_LOGOS: Record<string, string> = {
  Algeria: "/logos/teams/world-cup-2026/algeria.svg",
  Argentina: "/logos/teams/world-cup-2026/argentina.svg",
  Australia: "/logos/teams/world-cup-2026/australia.svg",
  Austria: "/logos/teams/world-cup-2026/austria.svg",
  Belgium: "/logos/teams/world-cup-2026/belgium.svg",
  "Bosnia-Herzegovina": "/logos/teams/world-cup-2026/bosnia-herzegovina.svg",
  Brazil: "/logos/teams/world-cup-2026/brazil.svg",
  Canada: "/logos/teams/world-cup-2026/canada.svg",
  "Cape Verde Islands": "/logos/teams/world-cup-2026/cape-verde-islands.svg",
  Colombia: "/logos/teams/world-cup-2026/colombia.svg",
  "Congo DR": "/logos/teams/world-cup-2026/congo-dr.svg",
  Croatia: "/logos/teams/world-cup-2026/croatia.svg",
  Curaçao: "/logos/teams/world-cup-2026/curacao.svg",
  Czechia: "/logos/teams/world-cup-2026/czechia.svg",
  Ecuador: "/logos/teams/world-cup-2026/ecuador.svg",
  Egypt: "/logos/teams/world-cup-2026/egypt.svg",
  England: "/logos/teams/world-cup-2026/england.svg",
  France: "/logos/teams/world-cup-2026/france.svg",
  Germany: "/logos/teams/world-cup-2026/germany.svg",
  Ghana: "/logos/teams/world-cup-2026/ghana.svg",
  Haiti: "/logos/teams/world-cup-2026/haiti.svg",
  Iran: "/logos/teams/world-cup-2026/iran.svg",
  Iraq: "/logos/teams/world-cup-2026/iraq.svg",
  "Ivory Coast": "/logos/teams/world-cup-2026/ivory-coast.svg",
  Japan: "/logos/teams/world-cup-2026/japan.svg",
  Jordan: "/logos/teams/world-cup-2026/jordan.svg",
  Mexico: "/logos/teams/world-cup-2026/mexico.svg",
  Morocco: "/logos/teams/world-cup-2026/morocco.svg",
  Netherlands: "/logos/teams/world-cup-2026/netherlands.svg",
  "New Zealand": "/logos/teams/world-cup-2026/new-zealand.svg",
  Norway: "/logos/teams/world-cup-2026/norway.svg",
  Panama: "/logos/teams/world-cup-2026/panama.svg",
  Paraguay: "/logos/teams/world-cup-2026/paraguay.svg",
  Portugal: "/logos/teams/world-cup-2026/portugal.svg",
  Qatar: "/logos/teams/world-cup-2026/qatar.svg",
  "Saudi Arabia": "/logos/teams/world-cup-2026/saudi-arabia.svg",
  Scotland: "/logos/teams/world-cup-2026/scotland.svg",
  Senegal: "/logos/teams/world-cup-2026/senegal.svg",
  "South Africa": "/logos/teams/world-cup-2026/south-africa.svg",
  "South Korea": "/logos/teams/world-cup-2026/south-korea.svg",
  Spain: "/logos/teams/world-cup-2026/spain.svg",
  Sweden: "/logos/teams/world-cup-2026/sweden.svg",
  Switzerland: "/logos/teams/world-cup-2026/switzerland.svg",
  Tunisia: "/logos/teams/world-cup-2026/tunisia.svg",
  Turkey: "/logos/teams/world-cup-2026/turkey.svg",
  "United States": "/logos/teams/world-cup-2026/united-states.svg",
  Uruguay: "/logos/teams/world-cup-2026/uruguay.svg",
  Uzbekistan: "/logos/teams/world-cup-2026/uzbekistan.svg",
};

function normalizeTeamLogoKey(teamName: string): string {
  return teamName
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/gi, " ")
    .trim()
    .toLowerCase();
}

const WORLD_CUP_TEAM_LOGO_ALIASES: Record<string, string> = {
  turkiye: "Turkey",
  turkey: "Turkey",
};

const NORMALIZED_WORLD_CUP_TEAM_LOGOS: Record<string, string> = Object.fromEntries(
  Object.entries(WORLD_CUP_TEAM_LOGOS).map(([name, path]) => [normalizeTeamLogoKey(name), path]),
);

export function resolveTeamLogo(
  teamName: string,
  remoteCrest: string | null,
  competition?: CompetitionCode | null,
): string | null {
  if (!competition || competition === "WC") {
    const normalized = normalizeTeamLogoKey(teamName);
    const alias = WORLD_CUP_TEAM_LOGO_ALIASES[normalized];
    return WORLD_CUP_TEAM_LOGOS[teamName] ?? (alias ? WORLD_CUP_TEAM_LOGOS[alias] : null) ?? NORMALIZED_WORLD_CUP_TEAM_LOGOS[normalized] ?? remoteCrest;
  }

  return remoteCrest;
}
