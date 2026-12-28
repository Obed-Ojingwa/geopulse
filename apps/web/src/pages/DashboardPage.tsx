import { area as turfArea } from "@turf/area";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import MapView from "../components/LazyMapView";
import AoiCard from "../components/AoiCard";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { Aoi, Job } from "../lib/types";

const today = () => new Date().toISOString().slice(0, 10);
const yearAgo = () => {
  const date = new Date();
  date.setFullYear(date.getFullYear() - 1);
  return date.toISOString().slice(0, 10);
};

function spanDays(from: string, to: string) {
  return Math.ceil((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86400000);
}

export default function DashboardPage() {
  const { token } = useAuth();
  const navigate = useNavigate();
  const [aois, setAois] = useState<Aoi[]>([]);
  const [selectedId, setSelectedId] = useState<string>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [drawing, setDrawing] = useState(false);
  const [polygon, setPolygon] = useState<GeoJSON.Polygon | null>(null);
  const [name, setName] = useState("");
  const [dateFrom, setDateFrom] = useState(yearAgo);
  const [dateTo, setDateTo] = useState(today);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const loadAois = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setAois(await apiFetch<Aoi[]>("/aois", token ?? undefined));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load your areas.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void loadAois();
  }, [loadAois]);

  const areaKm2 = useMemo(() => {
    if (!polygon) return null;
    return turfArea({ type: "Feature", properties: {}, geometry: polygon }) / 1_000_000;
  }, [polygon]);

  function startCreating() {
    setCreating(true);
    setDrawing(true);
    setPolygon(null);
    setFormError(null);
  }

  function cancelCreating() {
    setCreating(false);
    setDrawing(false);
    setPolygon(null);
    setFormError(null);
  }

  async function submitAoi(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!polygon || !token) return;
    setFormError(null);
    if (areaKm2 === null || areaKm2 <= 0) {
      setFormError("Draw a valid polygon before saving.");
      return;
    }
    if (areaKm2 > 25) {
      setFormError("The maximum area is 25 km². Redraw a smaller boundary.");
      return;
    }
    const span = spanDays(dateFrom, dateTo);
    if (span < 0 || span > 731) {
      setFormError("Choose a date range of no more than two years.");
      return;
    }
    setSaving(true);
    try {
      const result = await apiFetch<{ aoi: Aoi; job: Job }>("/aois", token, {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          geometry: polygon,
          date_from: dateFrom,
          date_to: dateTo,
        }),
      });
      setAois((existing) => [result.aoi, ...existing]);
      navigate(`/aois/${result.aoi.id}`);
    } catch (cause) {
      setFormError(cause instanceof Error ? cause.message : "The area could not be saved.");
    } finally {
      setSaving(false);
    }
  }

  const activeJobs = aois.filter((aoi) => aoi.latest_job && ["queued", "running"].includes(aoi.latest_job.status)).length;
  const areaTooLarge = areaKm2 !== null && areaKm2 > 25;

  return (
    <div className="page-content dashboard-page">
      <div className="page-heading dashboard-heading">
        <div>
          <p className="eyebrow">YOUR MONITORING WORKSPACE</p>
          <h1>Areas of interest</h1>
          <p className="page-subtitle">Satellite observations, organized around the places you care about.</p>
        </div>
        {!creating && (
          <button className="button button-primary" onClick={startCreating} type="button">
            <span aria-hidden="true">＋</span> New area
          </button>
        )}
      </div>

      <div className="dashboard-summary">
        <div><span className="summary-icon summary-green" aria-hidden="true">⌖</span><span><strong>{aois.length}</strong><small>Areas monitored</small></span></div>
        <div><span className="summary-icon summary-blue" aria-hidden="true">◷</span><span><strong>{activeJobs}</strong><small>Jobs in progress</small></span></div>
        <div><span className="summary-icon summary-amber" aria-hidden="true">↗</span><span><strong>{aois.reduce((sum, aoi) => sum + aoi.alert_count, 0)}</strong><small>Change alerts</small></span></div>
      </div>

      {error && <div className="notice notice-error" role="alert"><span>{error}</span><button className="text-button" onClick={() => void loadAois()} type="button">Retry</button></div>}

      {creating && (
        <section className="create-aoi-panel" aria-labelledby="create-aoi-title">
          <div className="create-aoi-copy">
            <div className="panel-title-row">
              <div>
                <p className="eyebrow">NEW MONITORING AREA</p>
                <h2 id="create-aoi-title">{polygon ? "Name and schedule your area" : "Draw your area on the map"}</h2>
              </div>
              <button className="icon-button" aria-label="Cancel area creation" onClick={cancelCreating} type="button">×</button>
            </div>
            {!polygon ? (
              <>
                <p>Click around the boundary to add points, then click the first point to finish.</p>
                <button className={`button ${drawing ? "button-secondary" : "button-primary"}`} onClick={() => setDrawing(!drawing)} type="button">
                  {drawing ? "Drawing enabled" : "Start drawing"}
                </button>
              </>
            ) : (
              <form className="create-aoi-form" onSubmit={submitAoi}>
                <label htmlFor="aoi-name">Area name</label>
                <input id="aoi-name" maxLength={80} onChange={(event) => setName(event.target.value)} placeholder="e.g. Ikeja, Lagos farmland" required value={name} />
                <div className="date-fields">
                  <div><label htmlFor="date-from">From</label><input id="date-from" max={dateTo || today()} onChange={(event) => setDateFrom(event.target.value)} required type="date" value={dateFrom} /></div>
                  <div><label htmlFor="date-to">To</label><input id="date-to" max={today()} min={dateFrom} onChange={(event) => setDateTo(event.target.value)} required type="date" value={dateTo} /></div>
                </div>
                <div className={`area-estimate ${areaTooLarge ? "area-estimate-error" : ""}`}>
                  <span>Estimated area</span><strong>{areaKm2?.toFixed(2)} km²</strong><small>Server validates the final area in the local UTM zone · max 25 km²</small>
                </div>
                {areaTooLarge && (
                  <p className="inline-error" id="aoi-area-limit" role="alert">
                    This boundary is too large to save. Choose Redraw and trace a smaller area under 25 km².
                  </p>
                )}
                {formError && <p className="inline-error" role="alert">{formError}</p>}
                <div className="form-actions">
                  <button className="button button-secondary" onClick={() => { setPolygon(null); setDrawing(true); }} type="button">Redraw</button>
                  <button
                    aria-describedby={areaTooLarge ? "aoi-area-limit" : undefined}
                    className="button button-primary"
                    disabled={saving || !name.trim() || (areaKm2 ?? 26) > 25}
                    type="submit"
                  >
                    {saving ? "Saving…" : areaTooLarge ? "Area too large" : "Save and process"}
                  </button>
                </div>
              </form>
            )}
          </div>
          <MapView aois={aois} drawing={drawing && !polygon} onDraw={(shape) => { setPolygon(shape); setDrawing(false); }} onSelect={setSelectedId} selectedId={selectedId} />
        </section>
      )}

      {!creating && (
        <section className="workspace-grid">
          <div className="map-panel">
            <div className="map-panel-heading"><div><p className="eyebrow">GEOGRAPHIC OVERVIEW</p><h2>Monitoring map</h2></div><span>{aois.length} {aois.length === 1 ? "area" : "areas"}</span></div>
            <MapView aois={aois} onSelect={(id) => navigate(`/aois/${id}`)} selectedId={selectedId} />
            <p className="map-attribution">Map tiles © OpenStreetMap contributors</p>
          </div>
          <div className="areas-panel">
            <div className="map-panel-heading"><div><p className="eyebrow">SAVED LOCATIONS</p><h2>Your areas</h2></div>{!loading && <span>{aois.length} total</span>}</div>
            {loading ? (
              <div className="loading-state"><span className="spinner" />Loading areas…</div>
            ) : aois.length ? (
              <div className="aoi-card-list">{aois.map((aoi) => <AoiCard aoi={aoi} key={aoi.id} />)}</div>
            ) : (
              <div className="empty-state"><span className="empty-state-icon" aria-hidden="true">⌖</span><h3>Your first area starts here</h3><p>Draw a boundary to discover satellite observations over time.</p><button className="button button-primary" onClick={startCreating} type="button">Create an area</button></div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
