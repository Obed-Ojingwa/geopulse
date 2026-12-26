# GeoPulse: Satellite Insights Delivery Platform

> A customer draws an area of interest (AOI) on a map. GeoPulse pulls free Sentinel-2 imagery for it, computes vegetation, water and built-up indices over time, shows them on a live dashboard, flags unusual change, and explains it in plain English with Gemini. Everything is also available through a keyed REST API, the way a satellite-data company would deliver it to customers.

This README is the build spec for the coding assistant. Read all of it before writing code. Follow the build order in section 12. Do not skip ahead.

---

## 0. Context and ground rules (read first)

- **Owner:** Obed, full-stack engineer. Stack he knows: Python/FastAPI, React/TypeScript, Supabase (Postgres), Vercel, Render.
- **Purpose:** an interview project for a satellite data and geospatial company (full-stack role covering web, mobile and desktop, with dashboards, APIs, geospatial time-series, cloud pipelines, auth, CI/CD, real-time data). It will be presented next to an existing project, GreenWatch AI (image-pair change detection with segmentation). GeoPulse is the delivery platform. GreenWatch is the analysis engine.
- **Deadline:** the interview is Tue 29 Dec 2026, 11:00 AM WAT. The code must be frozen by Mon 28 Dec. Optimise for a working end-to-end demo over feature count.
- **Honesty rules (non-negotiable):**
  - Everything shown must really work. No mocked charts, no fake data, no invented metrics or accuracy numbers.
  - Obed must be able to explain every file. Keep code simple and readable. Prefer plain, boring solutions. Add short comments explaining *why* for any geospatial step.
  - If something is a stub or not built, say so in the README "Limitations" section.
  - If you are unsure about an API detail (STAC asset names, SDK method names, model names, Supabase settings), check the current documentation or test it with a tiny script before building on it. Do not guess.
- **Working style:** one phase at a time, commit at the end of each phase with a clear message, and run the phase's acceptance checks before moving on. Ask Obed when a decision changes cost, hosting or scope.

---

## 1. Architecture decisions (final; change only if blocked)

| Concern | Decision | Why |
|---|---|---|
| Frontend | **Vite + React + TypeScript SPA**, deployed on **Vercel** | The app is an authenticated dashboard and needs no SSR. Fewer moving parts than Next.js, and it works on Vercel with a rewrite for client routing. |
| Map | **MapLibre GL JS** with OSM raster tiles (with attribution) and **terra-draw** for drawing AOIs | Open source, no API key. |
| Charts | **Recharts** | Simple and readable. |
| Installable app | **PWA** with a first-party web manifest and service worker | One codebase supports installation in compatible browsers; the service worker caches same-origin app assets only. A Tauri desktop shell is a stretch goal only. |
| Backend | **Python 3.12 + FastAPI**, deployed on **Render** as a **Docker web service** | Rasterio, shapely and pyproj need Python, and Docker demonstrates containerisation. |
| Database | **Supabase Postgres + PostGIS** | Spatial types, spatial indexes and queries. |
| Auth | **Supabase Auth** (email login) for the dashboard. Backend verifies the Supabase JWT. | Avoids hand-rolling password auth. |
| API access | **API keys** for `/v1/*` (hashed in the DB) | Models customer delivery. |
| Jobs | **DB-backed queue inside the API process** (no separate worker service) | Render's free tier has no background workers. See section 6. |
| Satellite data | **Earth Search STAC** (`https://earth-search.aws.element84.com/v1`), collection `sentinel-2-l2a`, read as Cloud-Optimized GeoTIFFs | Free, public, no key. |
| AI | **Google Gemini API** (free tier) via the `google-genai` SDK; model name in an env var | Free. See section 8. |
| Local dev | **Docker Compose** (postgis container, api, web) | Reproducible and runs without Supabase. |
| CI | **GitHub Actions** | Tests, lint and build on every push. |

### Hosting constraints to design around (known free-tier limits; verify current values)

1. **Render free web services sleep after about 15 minutes idle** and take roughly 30 to 60 seconds to wake. The frontend must show a clear "waking the server" state with a retry. Obed will ping `/health` about 10 minutes before the interview. Do not build workarounds that cost money.
2. **Render free has about 512 MB RAM.** Never download whole scenes. Read only the AOI window from each COG, process one scene at a time, and enforce the limits in section 5.
3. **In-flight jobs die when the instance sleeps or restarts.** Jobs are therefore rows in Postgres, with a heartbeat and a recovery step on startup (section 6).
4. **Supabase free projects pause after inactivity.** Obed will make sure the project is awake before the demo.
5. **Supabase connection strings:** the direct connection can be IPv6-only. From Render use the **Supavisor pooler** string. Session mode (port 5432) is the simplest choice. If you use transaction mode (port 6543), set psycopg's `prepare_threshold=None`.
6. **PostGIS on Supabase:** enable the extension (it normally lives in the `extensions` schema). Make sure `extensions` is on the role's `search_path`, or schema-qualify types. Test a geometry column creation early, in phase 1.

---

## 2. Repository layout

```
geopulse/
├─ README.md
├─ docker-compose.yml
├─ .github/workflows/ci.yml
├─ docs/
│  ├─ architecture.md        # diagram + decisions (Mermaid)
│  └─ demo-script.md
├─ apps/
│  ├─ api/
│  │  ├─ Dockerfile
│  │  ├─ pyproject.toml      # or requirements.txt
│  │  ├─ alembic/            # migrations
│  │  ├─ app/
│  │  │  ├─ main.py          # FastAPI app, lifespan starts the worker loop
│  │  │  ├─ config.py        # pydantic-settings, all env vars
│  │  │  ├─ db.py            # SQLAlchemy engine/session
│  │  │  ├─ models.py        # SQLAlchemy + GeoAlchemy2 models
│  │  │  ├─ schemas.py       # Pydantic request/response models
│  │  │  ├─ auth.py          # Supabase JWT verify, API key auth, roles
│  │  │  ├─ routers/         # aois.py, jobs.py, timeseries.py, keys.py, ai.py, v1.py, health.py
│  │  │  ├─ geo/
│  │  │  │  ├─ stac.py       # STAC search
│  │  │  │  ├─ raster.py     # windowed COG reads, masking
│  │  │  │  ├─ indices.py    # NDVI/NDWI/NDBI pure functions
│  │  │  │  └─ validate.py   # AOI validation, area in UTM
│  │  │  ├─ jobs/
│  │  │  │  ├─ queue.py      # claim/heartbeat/recover
│  │  │  │  └─ ingest.py     # the ingestion pipeline
│  │  │  ├─ analytics/
│  │  │  │  └─ alerts.py     # change detection
│  │  │  └─ ai/
│  │  │     ├─ gemini.py     # client wrapper + fallback
│  │  │     ├─ nlq.py        # natural-language → structured query
│  │  │     └─ brief.py      # analyst brief + numeric faithfulness check
│  │  └─ tests/
│  └─ web/
│     ├─ vite.config.ts
│     ├─ vercel.json         # SPA rewrite
│     └─ src/
│        ├─ pages/ (Login, Dashboard, AoiDetail, ApiKeys)
│        ├─ components/ (Map, DrawControl, TimeSeriesChart, JobProgress, AiPanel, ServerWaking)
│        └─ lib/ (api client, supabase client, sse)
```

---

## 3. Data model (Postgres + PostGIS)

All tables get `id uuid primary key default gen_random_uuid()` and `created_at timestamptz default now()` unless noted. Use Alembic migrations.

- `profiles` (`user_id uuid` references `auth.users`, `role text check in ('user','admin')` default `'user'`)
- `aois` (`owner_id`, `name`, `geom geometry(Polygon, 4326)` with a **GiST index**, `area_km2 numeric`, `date_from date`, `date_to date`)
- `scenes` (`stac_id text unique`, `acquired_at date`, `cloud_cover numeric`, `mgrs_tile text`)
- `observations` (`aoi_id`, `scene_id`, `acquired_at date`, `ndvi_mean`, `ndwi_mean`, `ndbi_mean`, `valid_fraction` (share of AOI pixels not masked), `n_pixels`; **unique (`aoi_id`, `scene_id`)**)
- `jobs` (`aoi_id`, `owner_id`, `status` in (`queued`,`running`,`done`,`failed`), `progress int`, `message text`, `error text`, `heartbeat_at`, `started_at`, `finished_at`)
- `alerts` (`aoi_id`, `observation_id`, `index_name`, `z_score`, `direction`, `acquired_at`)
- `api_keys` (`owner_id`, `name`, `key_hash` (sha256 hex), `prefix` (first 8 chars, for display), `revoked_at`, `last_used_at`)

**Security:** enable RLS on every table with **no policies**, so the Supabase auto-REST API cannot read them directly. The backend connects with a privileged role and enforces ownership in code. Explain this choice in the README. Never log or store raw API keys. Show the key to the user once on creation.

---

## 4. API

Dashboard routes (Supabase JWT, `Authorization: Bearer <jwt>`):

- `GET /health`: no auth, returns `{status, db: ok|down}`
- `POST /aois`: body is GeoJSON Polygon plus name and date range. Validates, stores, creates an ingestion job, and returns `{aoi, job}`
- `GET /aois`, `GET /aois/{id}`, `DELETE /aois/{id}` (owner only)
- `POST /aois/{id}/refresh`: queues another ingestion for new scenes
- `GET /jobs/{id}`: status and progress
- `GET /jobs/{id}/events`: Server-Sent Events progress stream (section 6)
- `GET /aois/{id}/timeseries?index=ndvi&from=&to=`
- `GET /aois/{id}/alerts`
- `POST /keys` (returns the plaintext key once), `GET /keys`, `DELETE /keys/{id}`
- `POST /ai/query`: natural-language question → structured query → results (section 8)
- `POST /ai/brief/{aoi_id}`: analyst brief

Customer delivery routes (API key in `X-API-Key`; read-only; rate-limited):

- `GET /v1/aois`
- `GET /v1/aois/{id}/timeseries?index=ndvi`
- `GET /v1/aois/{id}/alerts`

Cross-cutting rules: Pydantic validation on everything, consistent error JSON, CORS restricted to the Vercel origin and localhost (from env), OpenAPI docs at `/docs` (this is part of the demo), role check where an admin-only view exists (admins can list all jobs: `GET /admin/jobs`), and rate limiting with `slowapi` (note in the README that the limit is per-instance and in-memory).

---

## 5. Geospatial pipeline (`apps/api/app/geo`)

**AOI validation (`validate.py`)**
- Accept only a valid GeoJSON `Polygon` in EPSG:4326 (lon, lat order). Reject invalid or self-intersecting geometry with a clear error.
- Compute area by reprojecting to the correct **UTM zone** (derive the zone from the centroid longitude: `zone = floor((lon + 180) / 6) + 1`, EPSG `32600 + zone` for the northern hemisphere, `32700 + zone` for the southern). Never compute area in degrees.
- **Limits (free-tier protection):** max area 25 km², max date span 2 years, max 40 scenes per job. Return a helpful error that states the limit.

**STAC search (`stac.py`)**
- `pystac-client` against Earth Search v1, collection `sentinel-2-l2a`, `intersects=aoi`, the datetime range, and a filter `eo:cloud_cover < 60`. Sort by date.
- Persist scenes (`stac_id`, date, cloud cover, tile). Skip scenes already observed for this AOI (idempotent re-runs).

**Windowed COG read (`raster.py`), the core of the project**
- For each scene, open the needed assets by HTTPS: `green`, `red`, `nir`, `swir16`, `scl`. Confirm the current asset names from the item JSON before coding.
- Set GDAL options for efficient remote reads, e.g. `GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR`, `CPL_VSIL_CURL_ALLOWED_EXTENSIONS=.tif`, plus merged range requests.
- Reproject the AOI polygon to the **raster's CRS** (each tile has its own UTM CRS), compute the window with `rasterio.windows.from_bounds`, and read **only that window**. Bands have different resolutions (10 m visible/NIR, 20 m SWIR and SCL): read all of them onto the same 10 m grid using `out_shape` and the appropriate resampling (nearest for SCL, bilinear for reflectance).
- Mask pixels outside the polygon with `rasterio.features.geometry_mask`.
- **Cloud and quality mask** from the SCL band: drop classes 0 (no data), 1 (saturated), 3 (cloud shadow), 8 and 9 (cloud probability), 10 (cirrus). Record `valid_fraction`. **Skip the observation if `valid_fraction < 0.3`**.
- **Reflectance scaling:** Sentinel-2 L2A stores integers. Apply the scale and offset from the asset's STAC raster metadata (`raster:bands`). Scenes processed with baseline 04.00 or later (from late January 2022) include a **-1000 DN offset**, and ignoring it biases ratio indices. Handle both and write a unit test that shows the effect. Verify details against the STAC item metadata.
- Process **one scene at a time** and release arrays between scenes.

**Indices (`indices.py`, pure functions with unit tests)**
- NDVI = (NIR − Red) / (NIR + Red)
- NDWI (McFeeters) = (Green − NIR) / (Green + NIR)
- NDBI = (SWIR1 − NIR) / (SWIR1 + NIR)
- Guard against divide-by-zero, return NaN for invalid pixels, and use `numpy.nanmean` for the AOI mean.

**Change detection (`analytics/alerts.py`)**
- Compute a robust z-score of each observation against the AOI's own history using median and MAD. Require at least 8 observations. Flag `|z| > 2.5`.
- Vegetation is seasonal. State this limitation in the README. Where at least two years of data exist, compare each observation to the same calendar month in other years, and fall back to the whole history otherwise.

---

## 6. Jobs and real-time progress

- **Queue in Postgres:** a worker loop starts in the FastAPI `lifespan`. It claims one job at a time with `SELECT ... FOR UPDATE SKIP LOCKED`, sets `status='running'`, and updates `heartbeat_at` and `progress` after each scene.
- Run the blocking raster work off the event loop (`run_in_executor` or `asyncio.to_thread`). **Concurrency = 1.**
- **Recovery on startup:** any job with `status='running'` and a stale heartbeat (older than 2 minutes) goes back to `queued`. Ingestion is idempotent, so a resumed job continues safely.
- **Progress to the browser:** `GET /jobs/{id}/events` streams Server-Sent Events (`progress`, `message`, `status`). The browser's native `EventSource` cannot send an Authorization header, so use `@microsoft/fetch-event-source` on the frontend. **Fall back to polling `GET /jobs/{id}` every 2 seconds** if streaming fails.

---

## 7. Frontend (`apps/web`)

Pages:
1. **Login / sign-up** with Supabase Auth.
2. **Dashboard:** list of AOIs with status badges, plus a "New AOI" flow: draw a polygon on the map (terra-draw), name it, pick a date range, and see the area in km² and the limit before submitting.
3. **AOI detail:** map with the polygon, a time-series chart with an index selector (NDVI, NDWI, NDBI), alert markers on the chart, a scene table (date, cloud %, valid %), the live job progress bar, and the AI panel (section 8).
4. **API keys:** create, copy once, revoke. Show an example `curl` using the key.

UX requirements: loading and empty states everywhere, a clear **"server is waking up"** state (retry with backoff) for Render cold starts, readable errors from the API's error JSON, keyboard-accessible controls with labels, sufficient colour contrast, and a layout that works on a phone. Configure the PWA manifest and icons so it installs on Android and desktop Chrome.

`vercel.json` must rewrite all routes to `index.html`. Environment variables: `VITE_API_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`.

---

## 8. AI features (Gemini)

Use the `google-genai` SDK. Put the model name in `GEMINI_MODEL` and check Google AI Studio for the current free model and limits before starting. All Gemini calls live in `app/ai/gemini.py` with a timeout, one retry, and a fallback so the app still works when the API fails or is rate-limited.

**Core principle: the model never computes or invents numbers.** Code calculates, the model translates and narrates.

1. **Natural-language query (`nlq.py`).** Classify a user's prompt before taking action and keep answers within GeoPulse's geospatial scope. Time-series requests use function calling to select one AOI, index and date range; coordinates are calculated from stored geometry; distances use WGS 84 geodesic calculations between AOI centroids, to a user-supplied `[longitude, latitude]` point, or to the nearest saved area. Nigeria state questions use bundled 2022 first-level boundaries (geoBoundaries/GRID3, CC BY 4.0) and require no Gemini call or runtime geocoding service. State lookup identifies the AOI centroid's containing state, covers Nigeria only, and does not estimate the nearest state across borders. Capability and unsupported questions receive a clear text answer rather than a chart. The server validates model arguments, restricts indices, clamps dates, and checks AOI ownership. The UI only plots a chart for a time-series request. The analyst cannot display Sentinel raster imagery or interpret uploaded images.
2. **Analyst brief (`brief.py`).** Send Gemini a compact JSON of the computed statistics (dates, values, alerts, valid fractions) and ask for a short plain-English brief for a non-technical customer as JSON with `sentences: [{text, observation_ids}]`.
   - **Numeric faithfulness check:** extract every number from the generated text and verify that each appears (within rounding) in the input JSON. If any number fails, discard the brief and use the template fallback.
   - **Fallback:** a deterministic template-based brief built from the same statistics.
   - The UI shows each sentence with its linked observation ids, so every claim traces back to a database row.
3. Never put user secrets or API keys in prompts. Treat AOI names as untrusted text, and do not let them alter the instructions.

---

## 9. Security checklist

- JWT verification: prefer the project's JWKS endpoint (`https://<project>.supabase.co/auth/v1/.well-known/jwks.json`) if the project uses asymmetric signing keys, otherwise the legacy HS256 secret. Check the project's JWT settings and handle whichever applies. Validate `exp` and `aud`.
- Ownership check on every AOI, job, key and alert access. Add tests proving user A cannot read user B's data.
- API keys: 32+ random bytes, stored only as SHA-256, shown once, revocable, `last_used_at` updated.
- Never accept URLs from clients to fetch (no SSRF surface). The only outbound calls are to the STAC catalogue, the COG hrefs returned by it, and Gemini.
- Secrets only in env vars. Provide `.env.example` files. Nothing secret is committed.
- Parameterised queries only (ORM). Input size limits on request bodies.

---

## 10. Testing and CI

**Tests (pytest, target about 15 meaningful tests):**
- `indices`: known inputs give known outputs, NaN and zero-division handling, and the reflectance offset effect.
- `validate`: invalid polygon rejected, area computed in UTM (compare with a known polygon), limits enforced.
- `alerts`: a synthetic series with one outlier raises exactly one alert.
- `brief`: the numeric faithfulness check rejects a made-up number and accepts a correct one.
- API: auth required, ownership isolation, API key auth works and revoked keys fail, rate limit returns 429.
- One integration test of the ingestion pipeline using a small fixture raster (a tiny synthetic GeoTIFF) with no network.
- Frontend: `tsc --noEmit`, plus a couple of Vitest tests for the API client and chart data shaping.

**GitHub Actions (`ci.yml`):** on push and pull request, run backend (ruff, pytest with a `postgis/postgis` service container) and frontend (install, typecheck, test, build) jobs.

---

## 11. Deployment

- **Local:** `docker compose up` starts postgis, api and web. To run the frontend directly during development:
  ```powershell
  cd apps/web
  npm ci
  Copy-Item .env.example .env.local
  npm run dev
  ```
  The local API must be running with `DEV_LOGIN=true` to use passwordless local sign-in. For hosted auth, set `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`.
- **API on Render:** Create a Web Service from this repository using the Docker runtime. Set **Root Directory** to `apps/api`, **Dockerfile Path** to `Dockerfile`, and **Docker Context** to `.` (both paths are relative to the root directory). Set health check path to `/health` and leave the Docker start command unset: the Dockerfile runs migrations and starts Uvicorn on Render's `$PORT`. The job worker runs inside this API service; do not deploy a second worker service.
- **DB on Supabase:** enable PostGIS, run migrations against the **pooler** connection string, and enable RLS (no policies).
- **Web on Vercel:** Import this same repository as a separate project and set **Root Directory** to `apps/web` (not the repository root). Use the Vite framework preset, build command `npm run build`, and output directory `dist`. Keep the existing `apps/web/vercel.json` SPA rewrite.

**Environment variables (API):** `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_JWT_SECRET` (if HS256), `ALLOWED_ORIGINS`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `MAX_AOI_KM2` (25), `MAX_SCENES_PER_JOB` (40), `LOG_LEVEL`.

**Environment variables (web):** `VITE_API_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`. See [`apps/web/.env.example`](apps/web/.env.example).

Deploy Supabase first, then Render, then Vercel. Set Render's `DATABASE_URL` to the Supabase session-pooler connection string and `SUPABASE_URL` to the project URL. Keep `DEV_LOGIN=false` (the default); set `SUPABASE_JWT_SECRET` only if the project uses legacy HS256 tokens. Set `ALLOWED_ORIGINS` to the exact Vercel production origin (for example, `https://your-project.vercel.app`), plus any custom domain, comma-separated with no paths. Do not use `*`; preview deployments need their own explicitly listed origins if they should access the API. In Vercel, set `VITE_API_URL` to the Render service's HTTPS origin and set the Supabase URL and public anon key. Vite embeds these `VITE_*` values at build time, so redeploy after changing them. Never use the Supabase service-role key in Vercel or commit either service's secrets; local `.env` files are ignored by Git.

---

## 12. Build order and acceptance checks

Do these in order. Do not start a phase until the previous one passes its check.

**Phase 0: Proof of concept (a standalone script, about 1 hour).** For one hard-coded AOI near Ode-Remo, Ogun State (verify the coordinates on a map first, roughly 6.9° N, 3.7° E), search STAC, read one scene's window by HTTPS, apply the SCL mask and scaling, print NDVI, NDWI and NDBI. *Check:* the numbers are plausible (NDVI between −1 and 1, vegetation mostly positive, water NDWI positive over a river) and the script touches only a small amount of data, not a whole tile. If this fails, stop and tell Obed.

**Phase 1: Backend foundation.** Repo scaffold, config, DB models and migrations, PostGIS on local and on Supabase, `/health`, Supabase JWT auth, AOI CRUD with validation. *Check:* create an AOI through `/docs` with a real token, and see it in the database with a spatial index.

**Phase 2: Ingestion jobs.** Turn the phase 0 script into `ingest.py`, with the queue, heartbeat, recovery and idempotency, writing `scenes` and `observations`. *Check:* creating an AOI produces a job that finishes and fills the time series. Kill the server mid-job, restart, and the job resumes without duplicates.

**Phase 3: Time series, alerts and API keys.** Time-series and alerts endpoints, alert detection, API key issuing and auth, rate limiting, `/v1` routes. *Check:* `curl -H "X-API-Key: ..." /v1/aois/{id}/timeseries` returns data, and a revoked key returns 401.

**Phase 4: Frontend.** Login, dashboard, drawing flow, AOI detail with chart and progress (SSE with polling fallback), API keys page, waking-server state, PWA manifest. *Check:* full flow in the browser on desktop and on a phone-sized viewport, then installed as a PWA.

**Phase 5: AI.** Gemini wrapper with fallback, natural-language query, analyst brief with the faithfulness check, AI panel UI. *Check:* both features work with the real API, and both degrade gracefully when the key is removed.

**Phase 6: Quality and delivery.** Tests, CI green, Dockerfile, Compose, deploy to Vercel, Render and Supabase, `docs/architecture.md` (Mermaid diagram), `docs/demo-script.md`, final README polish. *Check:* the deployed URL works end to end from a clean browser profile.

**Phase 7 (only if everything above is done): stretch.** A GreenWatch integration button, PDF or GeoJSON export, or a Tauri shell. Do not start these at the cost of anything above.

**Cut order if time runs short** (cut first to last): stretch items, alerts UI polish, rate limiting, SSE (keep polling), natural-language query. Do not cut the ingestion pipeline, dashboard, auth, API keys, the brief with its faithfulness check, CI, or the README.

---

## 13. Demo data and demo script

- **Pre-ingest two AOIs on the deployed app** so the demo never depends on live network speed: (1) an area near Ode-Remo, Ogun State, for a vegetation and built-up story; (2) a river or floodplain (e.g. the Benue River near Makurdi) for an NDWI story. Verify both on a map first.
- **Demo script (about 3 minutes):** (1) open the dashboard, (2) draw a small new AOI and watch the live ingestion progress, (3) open a pre-ingested AOI and switch indices on the chart, (4) show an alert and its AI brief with the linked observation rows, (5) ask a natural-language question, (6) open the API keys page, create a key, call the API with `curl`, (7) show `/docs` and the green CI badge.
- Keep a **recorded fallback video** of the full flow in case the connection fails during the interview.

---

## 14. Limitations (keep this section honest and visible in the final README)

- One satellite source (Sentinel-2 L2A, 10 to 20 m resolution), and a revisit time of about 5 days at best, with scenes dropped for cloud.
- AOI mean statistics only, with no pixel-level maps, tiles or classification in this version.
- Change alerts are statistical flags and are affected by seasonality. They are not confirmed land-cover change.
- Free-tier hosting: cold starts, a small memory budget, and in-process jobs that can be interrupted. In production this would move to a managed queue (Kafka, RabbitMQ or SQS-style) and separate worker containers, with object storage for derived rasters.
- The app is an installable PWA, not a native mobile app. Its service worker does not cache API responses, and no Tauri desktop shell has been built; Tauri remains a stretch goal only.
- Rate limiting is per instance and in-memory.

---

## 15. What this project demonstrates (for Obed's interview talking points)

- **Frontend:** responsive React dashboard, geospatial visualisation, accessibility, PWA.
- **Backend:** REST API design, validation, auth (JWT plus API keys), RBAC, rate limiting.
- **Data:** PostGIS, spatial indexing, time-series storage, UTM-based area, CRS handling.
- **Geospatial and remote sensing:** STAC, Cloud-Optimized GeoTIFFs with windowed reads, cloud masking with SCL, reflectance scaling and offsets, spectral indices, statistical change detection.
- **Pipelines and reliability:** idempotent jobs, heartbeat and recovery, progress streaming, a clear path to Kafka or queues.
- **AI done safely:** function calling with server-side validation, a faithfulness check on generated numbers, and graceful fallback.
- **Engineering practice:** Docker, CI, tests, documentation, and honest limitations.
