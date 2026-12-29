# OPPTRIX AI

**Multi-Agent Business Research & Lead Intelligence Platform**

OPPTRIX AI helps teams discover potential business opportunities, enrich publicly available business information, prioritize leads with an explainable scoring model, and prepare personalized outreach drafts. It is designed for business development workflows across **healthcare, retail, and IT**.

<p align="center">
  <a href="https://opptrix-ai-frontend-ruby.vercel.app/">Live Application</a> ·
  <a href="https://opptrix-ai.onrender.com/api/health">API Health</a> ·
  <a href="https://opptrix-ai.onrender.com/docs">API Documentation</a>
</p>

---

## Project Status

OPPTRIX AI is a **hackathon MVP / working prototype**. The frontend and backend are deployed and connected. The five-agent workflow, lead scoring, analysis, and outreach-draft generation are implemented.

Live OpenStreetMap research depends on the availability and network access of the public Nominatim and Overpass services. When live retrieval is unavailable or returns too few results, the application can use clearly labelled simulated demo records. Demo records must not be represented as verified real businesses.

The current deployment is intended for demonstration and evaluation, not yet as a production service for sensitive business data. Persistent production storage, operational monitoring, and further security hardening should be completed before broader use.

## Live Demo

| Component | URL |
|---|---|
| Web application | https://opptrix-ai-frontend-ruby.vercel.app/ |
| Backend health | https://opptrix-ai.onrender.com/api/health |
| Interactive API docs | https://opptrix-ai.onrender.com/docs |

The backend is hosted on Render and the frontend is hosted on Vercel. Free-tier services may take time to wake after inactivity.

## Key Capabilities

- **Business research:** Search public OpenStreetMap data using Nominatim geocoding and Overpass queries.
- **Five-agent orchestration:** Coordinate research, extraction, scoring, analysis, and outreach through LangGraph.
- **Lead enrichment:** Extract available business details and retain source attribution.
- **Explainable lead scoring:** Rank prospects using configurable evidence and profile-fit criteria.
- **Lead management:** Filter, sort, compare, verify, update pipeline stages, and export leads.
- **Business analysis:** Generate concise insights from the discovered and scored records.
- **Outreach assistance:** Generate editable English or Tamil outreach drafts. Draft generation does not send messages.
- **Transparent fallback:** Clearly identify simulated sample data when live research is unavailable.

## Multi-Agent Workflow

```text
User Search
    |
    v
Research Agent
    |  Public-source discovery / labelled demo fallback
    v
Extraction Agent
    |  Business field extraction and normalization
    v
Scoring Agent
    |  Evidence-based lead scoring and tier assignment
    v
Analysis Agent
    |  Opportunity insights and summaries
    v
Outreach Agent
       Personalized draft preparation
```

The workflow is implemented with **LangGraph**. The configured scoring model uses the following weights:

| Criterion | Weight |
|---|---:|
| Evidence of need | 40 |
| Customer profile fit | 30 |
| Public contact information | 20 |
| Record completeness | 10 |
| **Total** | **100** |

Lead tiers are configured as **High (70–100)**, **Medium (40–69)**, and **Low (below 40)**.

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Backend API | Python, FastAPI, Pydantic |
| Agent orchestration | LangGraph |
| Generative AI | Google Gemini via Google GenAI SDK |
| Public business data | OpenStreetMap, Nominatim, Overpass API |
| Data storage | SQLite |
| Frontend hosting | Vercel |
| Backend hosting | Render |
| Version control | Git and GitHub |

## Repository Structure

```text
opptrix-ai/
├── backend/
│   ├── app/
│   │   ├── agents/          # Five-agent workflow and shared state
│   │   ├── config/          # Settings and industry/scoring configuration
│   │   ├── db/              # SQLite database and repository layer
│   │   ├── routers/         # FastAPI endpoints
│   │   └── schemas/         # Request and response models
│   ├── data/                # Sample demo dataset
│   ├── docs/                # Backend integration notes
│   ├── tests/               # Backend tests
│   ├── .env.example         # Backend configuration template
│   └── requirements.txt
├── docs/
│   └── frontend-integration.md
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── api/             # API client, hooks and types
│   │   ├── components/      # Reusable interface components
│   │   ├── mocks/           # Reference fixtures for development
│   │   └── pages/           # Application pages
│   ├── .env.example
│   ├── package.json
│   └── README.md
└── .gitignore
```

## Local Development

### Prerequisites

- Python 3.11 or newer (use a version supported by the installed dependencies).
- Node.js 20 or newer and npm.
- A Google Gemini API key for Gemini-powered generation. The application may use configured fallback behaviour when the key is unavailable.

### 1. Clone the repository

```bash
git clone https://github.com/muthuselvam15/opptrix-ai.git
cd opptrix-ai
```

### 2. Configure and run the backend

From the repository root, in Windows PowerShell:

```powershell
py -m venv backend\.venv
.\backend\.venv\Scripts\Activate.ps1
Copy-Item backend\.env.example backend\.env
pip install -r backend\requirements.txt
```

Add your Gemini key to `backend/.env`:

```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.6-flash
APP_ENV=development
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

Start the API:

```powershell
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Backend endpoints:

- Health: http://127.0.0.1:8000/api/health
- OpenAPI / Swagger UI: http://127.0.0.1:8000/docs

### 3. Configure and run the frontend

Open a second terminal from the repository root:

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

The local frontend is available at http://localhost:5173.

The default frontend API URL is `http://127.0.0.1:8000/api`. To use another backend, set `VITE_API_BASE_URL` in `frontend/.env`. Add the frontend origin to the backend's `CORS_ORIGINS` setting where required.

### 4. Quality checks

Backend tests:

```powershell
cd backend
python -m unittest discover -s tests -v
```

Frontend checks:

```powershell
cd frontend
npm run lint
npm run build
```

## API Overview

The backend exposes REST endpoints under `/api`. Interactive endpoint schemas are available at `/docs`.

| Area | Example endpoints |
|---|---|
| Health | `GET /api/health` |
| Industry configuration | `GET /api/config/industries` |
| Research | `POST /api/searches` |
| Search history and details | `GET /api/searches`, `GET /api/searches/{search_id}` |
| Agent progress | `GET /api/searches/{search_id}/stream` (Server-Sent Events) |
| Lead discovery | `GET /api/leads` |
| Lead details and comparison | `GET /api/leads/{lead_id}`, `GET /api/leads/compare` |
| Lead verification | `POST /api/leads/{lead_id}/verify` |
| Pipeline management | `PATCH /api/leads/{lead_id}/stage` |
| CSV export | `GET /api/leads/export.csv` |
| Outreach drafts | `GET /api/leads/{lead_id}/drafts`, `POST /api/leads/{lead_id}/drafts/generate` |

See [Frontend Integration Guide](docs/frontend-integration.md) for request examples, event payloads, and additional endpoint details.

## Data Sources and Responsible Use

- Live discovery uses public OpenStreetMap information through Nominatim and Overpass.
- OpenStreetMap listings may be incomplete or outdated. Verify business details directly before contacting a prospect.
- The application can fall back to the bundled sample dataset. Search results expose whether their data mode is `LIVE` or `SIMULATED`; keep that distinction visible.
- Lead scores are prioritization aids, not guarantees of intent, purchasing capacity, or business need.
- Outreach content is a draft for human review. The application does not automatically send outreach messages.

## Configuration and Secrets

- Keep real credentials in local environment files or deployment secret settings.
- Never commit `backend/.env`, `frontend/.env`, Gemini keys, database files, access tokens, or private customer data.
- Only expose non-secret frontend configuration through `VITE_*` variables.
- Use `.env.example` files as templates; replace example values locally.
- Rotate any credential that has been accidentally shared or committed.

## Known Limitations and Next Steps

- Reliability of live research depends on external public geocoding and Overpass services and the hosting provider's outbound network access.
- SQLite on an ephemeral hosting filesystem is not a durable production database; configure persistent storage or a managed database before relying on long-term records.
- Authentication, authorization, rate limiting, monitoring, backups, and deployment security require further production hardening.
- Live data should be validated in the deployed environment; fallback data is useful for demos but is not evidence of a successful live search.
- Add automated CI checks and broader end-to-end coverage as the product matures.

## Contributing

1. Create a feature branch.
2. Keep changes focused and add or update tests.
3. Run backend tests and frontend lint/build checks.
4. Do not commit secrets, local databases, generated build output, or virtual environments.
5. Open a pull request with a clear summary and test results.

## License

No license file is currently included. Unless a license is added, the repository's code is not granted an open-source license by default.
