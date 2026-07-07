import type { EnhancedMatchAnalysisItem, EnhancedMarketOpportunityItem } from "@shared/types";

export interface OppWithMatch {
  opp: EnhancedMarketOpportunityItem;
  match: EnhancedMatchAnalysisItem;
}

const CONFIDENCE_RANK: Record<EnhancedMarketOpportunityItem["confidence"], number> = {
  HIGH: 3,
  MEDIUM: 2,
  LOW: 1,
};

export function compareDashboardOpportunities(a: OppWithMatch, b: OppWithMatch): number {
  const confidenceDelta = CONFIDENCE_RANK[b.opp.confidence] - CONFIDENCE_RANK[a.opp.confidence];
  if (confidenceDelta !== 0) return confidenceDelta;

  const scoreDelta = b.opp.composite_score - a.opp.composite_score;
  if (scoreDelta !== 0) return scoreDelta;

  const stakeDelta = b.opp.risk.stake_units - a.opp.risk.stake_units;
  if (stakeDelta !== 0) return stakeDelta;

  return b.opp.pricing.ev_blended - a.opp.pricing.ev_blended;
}
