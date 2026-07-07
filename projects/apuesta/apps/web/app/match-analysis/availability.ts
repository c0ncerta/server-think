import type { MatchOddsAvailability } from "@shared/types";

import { getBookmakerLabel } from "@/lib/constants";

export function getAvailabilityBadgeLabel(availability: MatchOddsAvailability): string {
  switch (availability.status) {
    case "missing_requested_bookmaker":
      return `Sin ${getBookmakerLabel(availability.requested_bookmaker) ?? availability.requested_bookmaker}`;
    case "missing_supported_markets":
      return "Mercados fuera";
    case "missing_all_odds":
      return "Sin cuotas";
    default:
      return "Disponible";
  }
}
