# OPPTRIX AI — Frontend Integration Guide

> This document describes how the React/Vite/Tailwind frontend connects to the FastAPI backend.

## 1. Running the Backend

From the repo root:

```powershell
# Activate virtual environment (Windows PowerShell)
.\backend\.venv\Scripts\Activate.ps1

# Copy env template and add your GEMINI_API_KEY (never commit .env!)
Copy-Item backend\.env.example backend\.env

# Start FastAPI on port 8000
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- **Base URL:** `http://127.0.0.1:8000`
- **Interactive OpenAPI docs:** `http://127.0.0.1:8000/docs`
- **Health check:** `GET http://127.0.0.1:8000/api/health`

## 2. CORS Configuration

Default allowed origins in `backend/.env` / `backend/app/config/settings.py`:

```env
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

If your Vite dev server runs on a different port or LAN IP (e.g. for mobile PWA testing), append it as a comma-separated value to `CORS_ORIGINS` in `backend/.env` and restart Uvicorn.

## 3. Mock JSONs (Parallel Development)

All mock JSONs match the live API response shapes and live in:

```text
frontend/src/mocks/
├── industries.json      # GET /api/config/industries
├── searches.json        # GET /api/searches
├── search_detail.json   # GET /api/searches/{search_id}
├── leads.json           # GET /api/leads
├── lead_detail.json     # GET /api/leads/{lead_id}
└── drafts.json          # GET /api/leads/{lead_id}/drafts
```

## 4. Core API Endpoints & Sample Requests

### Config (Industry cards & scoring weights)
```http
GET /api/config/industries
```
Returns `version`, `scoring_weights` (`evidence_of_need: 40`, `customer_profile_fit: 30`, `public_contact: 20`, `record_completeness: 10`), `tier_thresholds` (`high_min: 70`, `medium_min: 40`), and `industries[]`.

### Start a Search (Returns `202 Accepted`)
```http
POST /api/searches
Content-Type: application/json

{
  "industry": "healthcare",
  "location": "Chennai",
  "service_offered": "Online appointment booking & automated reminders",
  "ideal_customer": "Small independent clinics with 2+ doctors and a public website",
  "force_demo": false
}
```
Response:
```json
{
  "search_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "PENDING",
  "stream_url": "/api/searches/550e8400-e29b-41d4-a716-446655440000/stream"
}
```
> **Note:** When `ideal_customer` contains SMB keywords (`small`, `medium`, `smb`, `sme`, `independent`, `local`, `boutique`, `startup`, etc.), the backend automatically excludes known large companies/chains using OSM `brand`, `brand:wikidata`, `operator` tags and `large_company_exclusions` in `backend/app/config/industries.json`. The excluded count and sample reasons appear in the `research` SSE event payload.

### Stream Live Agent Relay (SSE)
Open an `EventSource` to:
```js
const es = new EventSource(`http://127.0.0.1:8000${stream_url}`);

es.addEventListener("agent_event", (e) => {
  const event = JSON.parse(e.data);
  // event.agent_name: "research" | "extraction" | "scoring" | "analysis" | "outreach"
  // event.status: "pending" | "running" | "completed" | "fallback" | "error"
  // event.message: human-readable status message
  // event.payload: structured metadata (excluded_count, live_website_checks_succeeded, etc.)
});

es.addEventListener("done", (e) => {
  const summary = JSON.parse(e.data);
  // { search_id, data_mode, actual_data_location, fallback_notice, total_leads }
  es.close();
});

es.addEventListener("error", () => {
  es.close();
});
```

If you connect to `/stream` for an already-completed `search_id`, it replays the persisted `agent_events` and emits `done`.

### List / Filter / Sort Leads
```http
GET /api/leads?search_id=<id>&tier=High&data_mode=LIVE&stage=New&q=clinic&sort=score_desc
```
Sort options: `score_desc` | `score_asc` | `name_asc` | `recent`.

### Lead Detail (Score Receipt & Evidence Locker)
```http
GET /api/leads/{lead_id}
```
- **Stale data warning:** Live records include `source_name: "OpenStreetMap (Overpass API) — may be outdated"` and `raw_tags.data_freshness_note`.
- **Unverified fields:** Missing size/doctor count is `"Unverified"`. Missing OSM tags give `0` evidence points.
- **Data honesty:** Always render the `LIVE` or `SIMULATED` badge and, when `fallback_notice` is present on a search, display it clearly (never show a sample Chennai record as another city).

### Update Pipeline Stage
```http
PATCH /api/leads/{lead_id}/stage
Content-Type: application/json

{ "pipeline_stage": "Contacted" }
```
Stages: `New` | `Contacted` | `Replied` | `Won`.

### Manual Verification ("User verified")
Allows the user to confirm an observed need or profile fit with a short note and optional link. Updates the Score Receipt item to `verification_status: "user_verified"` and recalculates `score_total` and `score_tier`.
```http
POST /api/leads/{lead_id}/verify
Content-Type: application/json

{
  "criterion": "evidence_of_need",
  "confirmed": true,
  "note": "Called front desk; confirmed no online booking link exists.",
  "evidence_url": "https://example.org/clinic-booking-note"
}
```
Optional field: `"points_awarded"` (defaults to `30` for `evidence_of_need` or `20` for `customer_profile_fit` when `confirmed: true`, `0` when `confirmed: false`; always capped at `max_points`).

### Compare up to 3 Leads
```http
GET /api/leads/compare?ids=id1,id2,id3
```

### Export CSV
```http
GET /api/leads/export.csv?search_id=<id>
```

### Outreach Drafts (On-Demand Only, No Send)
```http
GET  /api/leads/{lead_id}/drafts
POST /api/leads/{lead_id}/drafts/generate   # Body: { "language": "en" | "ta", "tone": "consultative" | "concise" }
PUT  /api/leads/{lead_id}/drafts/en         # Body: { "subject": "...", "body": "..." }
```
Check `draft.source`: `"gemini"` or `"template"`. Always display a badge if `"template"` was used.

### Search History
```http
GET    /api/searches?limit=50
GET    /api/searches/{search_id}
DELETE /api/searches/{search_id}
```

## 5. Secrets Safety
- `GEMINI_API_KEY` and `GEMINI_MODEL` live strictly in `backend/.env`.
- The frontend never receives API keys and never calls Gemini or Overpass directly.
