What it does

A customer draws an area of interest (AOI) on a map, such as a farm, a site or a district near Ode-Remo. GeoPulse then does four things:

Pulls free Sentinel-2 scenes for that area from a public STAC catalogue.
Computes NDVI, NDWI and NDBI over time, ignoring cloudy scenes.
Shows a time-series dashboard on the map.
Flags unusual changes, and an AI analyst (Gemini) explains them in plain English.

Everything is also available through a keyed API, as a customer would receive it.

Architecture
React + TS + MapLibre (PWA)  ──►  FastAPI  ──►  Postgres + PostGIS
   (web / phone / desktop)          │   ▲
                                    ▼   │
                           Background worker ──► STAC catalogue (Sentinel-2 COGs)
                                    │
                                    └──► Gemini API (explain + NL queries)
Scope

Must have (this is the demo):

Ingestion worker: takes an AOI polygon, searches the Earth Search STAC catalogue (earth-search.aws.element84.com/v1, collection sentinel-2-l2a, no key needed), and filters by cloud cover.
Windowed COG reads: use rasterio to read only the AOI window from the Cloud-Optimized GeoTIFFs, never the whole scene. This single choice shows real geospatial engineering. Compute the indices and store one row per AOI per date.
Dashboard: map with the AOI, a time-series chart per index, and a scene list with cloud percentage.
Job progress: live progress through Server-Sent Events or WebSockets, since ingestion takes time.
Auth and API keys: users log in, create API keys, and call /v1/aois/{id}/timeseries with a key. Add role checks and rate limiting.
AI analyst (Gemini): two features, described below.

Should have:

Change alerts when an index moves beyond a threshold against its seasonal baseline.
Docker Compose to run the whole stack with one command.
GitHub Actions running tests and lint, plus about 10 real tests covering index maths, CRS handling and the API.
A README with an architecture diagram and a "limitations" section.

Stretch (only if you're ahead of schedule):

Tauri desktop wrapper.
A GreenWatch integration: a "run building and tree segmentation on this AOI" button that calls your existing project.
Export a PDF or GeoJSON report.
The AI part
Natural-language queries: a user types "show vegetation decline near my site since March". Gemini function calling turns this into a structured query (AOI, index, date range) that your API executes. The model picks parameters. It never touches the data.
Analyst briefs: you send Gemini the computed statistics as JSON, and it writes a short report for a non-technical customer, citing the dates and values it was given.
The rule to say out loud: the LLM never computes numbers. Code calculates, the model narrates, and every figure in the brief links to its source row. This is the same principle as GreenWatch, and it shows you know how to use AI safely in a data product.
Gemini's free tier and model names change, so check the current model and limits in Google AI Studio before you start. Add a fallback so the app still works if the API is down or rate-limited.
Data model
users, api_keys
aois (geometry, SRID 4326)
scenes (STAC id, date, cloud %)
observations (aoi, scene, ndvi, ndwi, ndbi)
alerts
jobs (status and progress)

Add a GiST index on AOI geometry and use ST_Transform to UTM 31N for any area calculation. Panels like that detail.

Cover web, mobile and desktop honestly

Build it as an installable PWA: it works in the browser, installs on a phone, and installs as a desktop app from Chrome. Say exactly that: "one codebase, installable on all three, and a Tauri shell is the next step." Don't claim a native mobile app you didn't build.