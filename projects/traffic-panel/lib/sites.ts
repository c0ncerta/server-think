import type { TrafficSite } from "@/lib/types";

const DEFAULT_SITES = "apuesta:Apuesta";

export function parseTrafficSites(raw: string | undefined): TrafficSite[] {
  const source = raw?.trim() || DEFAULT_SITES;
  const items = source
    .split(",")
    .map((entry) => entry.trim())
    .filter(Boolean)
    .map((entry) => {
      const [keyPart, labelPart] = entry.split(":");
      const key = keyPart?.trim().toLowerCase();
      if (!key) {
        return null;
      }
      return {
        key,
        label: labelPart?.trim() || key,
      };
    })
    .filter((item): item is TrafficSite => item !== null);

  return items.length > 0 ? items : [{ key: "apuesta", label: "Apuesta" }];
}
