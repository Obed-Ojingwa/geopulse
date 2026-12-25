import { Link } from "react-router-dom";
import type { Aoi } from "../lib/types";

const statusLabel = (status: string | undefined) => {
  if (!status) return "No data yet";
  if (status === "done") return "Up to date";
  if (status === "failed") return "Needs attention";
  return status === "queued" ? "Queued" : "Processing";
};

function Sparkline({ aoi }: { aoi: Aoi }) {
  const points = aoi.ndvi_recent;
  if (!points.length) return <div className="sparkline-empty">No clear observations yet</div>;
  const values = points.map((point) => point.value);
  const low = Math.min(...values);
  const range = Math.max(...values) - low || 1;
  const coordinates = points.map((point, index) => {
    const x = points.length === 1 ? 50 : 4 + (index / (points.length - 1)) * 92;
    const y = 31 - ((point.value - low) / range) * 25;
    return `${x},${y}`;
  });
  return (
    <svg className="aoi-sparkline" viewBox="0 0 100 36" role="img" aria-label={`Recent NDVI trend for ${aoi.name}`}>
      <polyline points={coordinates.join(" ")} />
    </svg>
  );
}

export default function AoiCard({ aoi }: { aoi: Aoi }) {
  const status = aoi.latest_job?.status;
  return (
    <Link className="aoi-card" to={`/aois/${aoi.id}`}>
      <div className="aoi-card-top">
        <span className="aoi-glyph" aria-hidden="true">⌖</span>
        <span className={`status-pill status-${status ?? "empty"}`}>{statusLabel(status)}</span>
      </div>
      <h3>{aoi.name}</h3>
      <p className="aoi-card-meta">{aoi.area_km2.toFixed(2)} km² <span>·</span> {aoi.alert_count} alerts</p>
      <Sparkline aoi={aoi} />
      <span className="card-link">View observations <span aria-hidden="true">→</span></span>
    </Link>
  );
}
