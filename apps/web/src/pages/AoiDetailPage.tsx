import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import JobProgress from "../components/JobProgress";
import MapView from "../components/LazyMapView";
import TimeSeriesChart from "../components/TimeSeriesChart";
import AiPanel from "../components/AiPanel";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDate, percent } from "../lib/format";
import type { Aoi, Alert, IndexName, Job, Observation, Timeseries } from "../lib/types";

const indexOptions: IndexName[] = ["ndvi", "ndwi", "ndbi"];

export default function AoiDetailPage() {
  const { aoiId } = useParams();
  const { token } = useAuth();
  const navigate = useNavigate();
  const [aoi, setAoi] = useState<Aoi | null>(null);
  const [series, setSeries] = useState<Timeseries | null>(null);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [observations, setObservations] = useState<Observation[]>([]);
  const [job, setJob] = useState<Job | null>(null);
  const [index, setIndex] = useState<IndexName>("ndvi");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const loadedCompletion = useRef<string | null>(null);

  const load = useCallback(async () => {
    if (!token || !aoiId) return;
    setLoading(true);
    setError(null);
    try {
      const [area, measurements, sceneRows, alertRows] = await Promise.all([
        apiFetch<Aoi>(`/aois/${aoiId}`, token),
        apiFetch<Timeseries>(`/aois/${aoiId}/timeseries?index=${index}`, token),
        apiFetch<Observation[]>(`/aois/${aoiId}/observations`, token),
        apiFetch<Alert[]>(`/aois/${aoiId}/alerts`, token),
      ]);
      setAoi(area);
      setSeries(measurements);
      setObservations(sceneRows);
      setAlerts(alertRows);
      setJob(area.latest_job);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load this area.");
    } finally {
      setLoading(false);
    }
  }, [aoiId, index, token]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (job?.status !== "done" || loadedCompletion.current === job.id) return;
    loadedCompletion.current = job.id;
    void load();
  }, [job?.id, job?.status, load]);

  async function refresh() {
    if (!token || !aoiId) return;
    setBusy(true);
    setActionError(null);
    try {
      setJob(await apiFetch<Job>(`/aois/${aoiId}/refresh`, token, { method: "POST" }));
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "Could not queue a refresh.");
    } finally {
      setBusy(false);
    }
  }

  async function deleteAoi() {
    if (!token || !aoiId || !window.confirm(`Delete “${aoi?.name ?? "this area"}” and its observations?`)) return;
    setBusy(true);
    setActionError(null);
    try {
      await apiFetch<void>(`/aois/${aoiId}`, token, { method: "DELETE" });
      navigate("/", { replace: true });
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "Could not delete this area.");
      setBusy(false);
    }
  }

  if (loading && !aoi) {
    return <div className="page-content"><div className="loading-state page-loading"><span className="spinner" />Loading area…</div></div>;
  }
  if (error && !aoi) {
    return <div className="page-content"><div className="notice notice-error" role="alert">{error}<button className="text-button" onClick={() => void load()} type="button">Retry</button></div><Link className="text-link" to="/">← Back to areas</Link></div>;
  }
  if (!aoi) return null;

  const usedObservations = observations.filter((observation) => observation.used);
  const latestDate = usedObservations.at(-1)?.date;
  const visibleAlerts = alerts.filter((alert) => alert.index === index);

  return (
    <div className="page-content detail-page">
      <div className="breadcrumb"><Link to="/">Areas</Link><span>/</span><span>{aoi.name}</span></div>
      <div className="page-heading detail-heading">
        <div>
          <p className="eyebrow">AREA OF INTEREST · {aoi.area_km2.toFixed(2)} KM²</p>
          <h1>{aoi.name}</h1>
          <p className="page-subtitle">{formatDate(aoi.date_from)} — {formatDate(aoi.date_to)} <span>·</span> Contains modified Copernicus Sentinel data</p>
        </div>
        <div className="heading-actions">
          <button className="button button-secondary" disabled={busy} onClick={() => void refresh()} type="button">{busy ? "Working…" : "↻ Refresh scenes"}</button>
          <button className="icon-button danger-icon" aria-label="Delete this area" disabled={busy} onClick={() => void deleteAoi()} type="button">⌫</button>
        </div>
      </div>
      {actionError && <div className="notice notice-error" role="alert">{actionError}</div>}
      {error && <div className="notice notice-error" role="alert">{error}<button className="text-button" onClick={() => void load()} type="button">Retry</button></div>}
      {job && <JobProgress job={job} onChange={setJob} token={token ?? ""} />}

      <div className="detail-stat-grid">
        <div className="detail-stat"><span className="stat-icon stat-green" aria-hidden="true">⌖</span><span><small>Area size</small><strong>{aoi.area_km2.toFixed(2)} <em>km²</em></strong></span></div>
        <div className="detail-stat"><span className="stat-icon stat-blue" aria-hidden="true">▥</span><span><small>Clear observations</small><strong>{usedObservations.length}</strong></span></div>
        <div className="detail-stat"><span className="stat-icon stat-amber" aria-hidden="true">↗</span><span><small>Change alerts</small><strong>{alerts.length}</strong></span></div>
        <div className="detail-stat"><span className="stat-icon stat-violet" aria-hidden="true">◷</span><span><small>Latest clear scene</small><strong>{latestDate ? formatDate(latestDate) : "—"}</strong></span></div>
      </div>

      <div className="detail-grid">
        <div className="detail-main-column">
          <TimeSeriesChart points={series?.points ?? []} index={index} onIndexChange={setIndex} />
          <section className="scene-card">
            <div className="section-heading"><div><p className="eyebrow">CATALOGUE SCENES</p><h2>Recent observations</h2></div><span>{observations.length} scenes</span></div>
            {observations.length ? (
              <div className="table-scroll">
                <table>
                  <thead><tr><th scope="col">Acquired</th><th scope="col">Cloud cover</th><th scope="col">Usable area</th><th scope="col">Status</th><th scope="col">Scene</th></tr></thead>
                  <tbody>{[...observations].reverse().map((observation) => (
                    <tr id={`observation-${observation.id}`} key={observation.id}>
                      <td>{formatDate(observation.date)}</td>
                      <td>{observation.cloud_cover.toFixed(1)}%</td>
                      <td>{percent(observation.valid_fraction)}</td>
                      <td><span className={`table-status ${observation.used ? "table-status-good" : "table-status-muted"}`}>{observation.used ? "Included" : "Cloud masked"}</span></td>
                      <td title={observation.stac_id}>{observation.mgrs_tile}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            ) : <p className="table-empty">Scenes will appear here when the ingestion job completes.</p>}
          </section>
          <AiPanel aoiId={aoi.id} token={token ?? ""} />
        </div>
        <aside className="detail-side-column">
          <section className="detail-map-card">
            <div className="section-heading"><div><p className="eyebrow">BOUNDARY</p><h2>Area map</h2></div></div>
            <MapView aois={[aoi]} selectedId={aoi.id} />
            <p className="map-attribution">© OpenStreetMap contributors</p>
          </section>
          <section className="alerts-card">
            <div className="section-heading"><div><p className="eyebrow">CHANGE DETECTION</p><h2>{index.toUpperCase()} alerts</h2></div><span>{visibleAlerts.length}</span></div>
            {visibleAlerts.length ? visibleAlerts.map((alert) => (
              <article className="alert-row" key={alert.id}>
                <span className={`alert-direction ${alert.direction}`} aria-hidden="true">{alert.direction === "increase" ? "↗" : "↘"}</span>
                <span><strong>{alert.direction === "increase" ? "Unusual increase" : "Unusual decrease"}</strong><small>{formatDate(alert.date)} · z-score {alert.z_score.toFixed(1)}</small></span>
              </article>
            )) : <p className="quiet-note">No unusual {index.toUpperCase()} observations flagged. Alerts are statistical signals, not confirmed land-cover change.</p>}
          </section>
          <p className="data-note">Sentinel-2 observations are affected by clouds, revisit timing and seasonality. Indices summarize the AOI; they are not pixel-level classifications.</p>
        </aside>
      </div>
    </div>
  );
}

export { indexOptions };
