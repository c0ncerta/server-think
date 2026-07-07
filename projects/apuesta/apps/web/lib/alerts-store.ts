"use client";

const STORAGE_KEY = "apuesta-pro-alerts-settings";
const DISMISSED_STORAGE_KEY = "apuesta-pro-alerts-dismissed";
const MAX_DISMISSED_ALERTS = 100;

export interface AlertSettings {
  /** Minimum EV % to trigger an alert (default: 5) */
  minEvPct: number;
  /** Only alert for these confidence levels (default: ["HIGH"]) */
  confidenceLevels: string[];
  /** Whether the alert banner is enabled */
  enabled: boolean;
  /** Whether browser notifications are enabled */
  browserNotifications: boolean;
}

const DEFAULTS: AlertSettings = {
  minEvPct: 5,
  confidenceLevels: ["HIGH"],
  enabled: true,
  browserNotifications: true,
};

export function loadAlertSettings(): AlertSettings {
  if (typeof window === "undefined") return DEFAULTS;
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULTS;
    const parsed = JSON.parse(raw) as Partial<AlertSettings>;
    return { ...DEFAULTS, ...parsed };
  } catch {
    return DEFAULTS;
  }
}

export function saveAlertSettings(settings: AlertSettings): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
  } catch {
    // quota exceeded — silently ignore
  }
}

export function loadDismissedAlertIds(): string[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = localStorage.getItem(DISMISSED_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter((item): item is string => typeof item === "string" && item.trim().length > 0)
      .slice(0, MAX_DISMISSED_ALERTS);
  } catch {
    return [];
  }
}

export function saveDismissedAlertIds(ids: Iterable<string>): void {
  try {
    const normalized = Array.from(
      new Set(
        Array.from(ids).filter((item): item is string => typeof item === "string" && item.trim().length > 0),
      ),
    ).slice(0, MAX_DISMISSED_ALERTS);
    localStorage.setItem(DISMISSED_STORAGE_KEY, JSON.stringify(normalized));
  } catch {
    // quota exceeded — silently ignore
  }
}
