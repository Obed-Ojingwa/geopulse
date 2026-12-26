export type IndexName = "ndvi" | "ndwi" | "ndbi";
export type JobStatus = "queued" | "running" | "done" | "failed";

export interface Job {
  id: string;
  aoi_id: string;
  status: JobStatus;
  progress: number;
  message: string;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface SparkPoint {
  date: string;
  value: number;
}

export interface Aoi {
  id: string;
  name: string;
  geometry: GeoJSON.Polygon;
  area_km2: number;
  date_from: string;
  date_to: string;
  created_at: string;
  latest_job: Job | null;
  alert_count: number;
  ndvi_recent: SparkPoint[];
}

export interface TimeseriesPoint {
  observation_id: string;
  date: string;
  value: number;
  valid_fraction: number;
  baseline_median: number | null;
  expected_low: number | null;
  expected_high: number | null;
  z_score: number | null;
  baseline: "seasonal" | "history" | null;
  is_alert: boolean;
}

export interface Timeseries {
  aoi_id: string;
  index: IndexName;
  points: TimeseriesPoint[];
  attribution: string;
}

export interface Observation {
  id: string;
  date: string;
  stac_id: string;
  mgrs_tile: string;
  cloud_cover: number;
  valid_fraction: number;
  used: boolean;
  ndvi: number | null;
  ndwi: number | null;
  ndbi: number | null;
}

export interface Alert {
  id: string;
  observation_id: string;
  index: IndexName;
  z_score: number;
  direction: "increase" | "decrease";
  date: string;
}

export interface ApiKey {
  id: string;
  name: string;
  prefix: string;
  created_at: string;
  revoked_at: string | null;
  last_used_at: string | null;
}

export interface CreatedApiKey extends ApiKey {
  key: string;
}

export interface BriefSentence {
  text: string;
  observation_ids: string[];
}

export interface Brief {
  source: "gemini" | "template";
  note: string | null;
  sentences: BriefSentence[];
}

export interface AiQuery {
  understood: boolean;
  message: string;
  source: "gemini" | "rules";
  intent: "timeseries" | "coordinates" | "location" | "distance" | "capabilities" | "unsupported";
  aoi_name: string | null;
  query: {
    aoi_id: string;
    index: IndexName;
    date_from: string;
    date_to: string;
  } | null;
  timeseries: Timeseries | null;
}

export interface CurrentUser {
  user_id: string;
  email: string | null;
  role: "user" | "admin";
}
