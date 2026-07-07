export interface TrafficSite {
  key: string;
  label: string;
}

export interface TrafficTopMetricItem {
  value: string;
  count: number;
}

export interface TrafficEventItem {
  id: number;
  site_key: string;
  timestamp: string;
  source: string;
  event: string;
  outcome: string;
  method: string | null;
  path: string | null;
  client_ip: string | null;
  user_agent: string | null;
  email: string | null;
  status_code: number | null;
  perimeter_gate: boolean;
  meta: Record<string, unknown>;
}

export interface TrafficSummaryResponse {
  generated_at: string;
  site_key: string;
  window_hours: number;
  total_events: number;
  unique_ips: number;
  denied_events: number;
  rate_limited_events: number;
  top_paths: TrafficTopMetricItem[];
  top_ips: TrafficTopMetricItem[];
  top_events: TrafficTopMetricItem[];
  top_outcomes: TrafficTopMetricItem[];
}

export interface TrafficEventsResponse {
  generated_at: string;
  site_key: string;
  window_hours: number;
  limit: number;
  total: number;
  items: TrafficEventItem[];
}
