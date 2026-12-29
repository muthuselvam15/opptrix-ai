# OPPTRIX AI — Frontend

React + TypeScript + Vite frontend for the OPPTRIX AI multi-agent business research and lead intelligence platform.

## Requirements

- Node.js 20 or newer
- npm
- A running OPPTRIX AI backend

## Setup

From the repository root:

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

Open http://localhost:5173.

By default, `VITE_API_BASE_URL` points to `http://127.0.0.1:8000/api`. Update this value in `.env` to connect to another backend. The corresponding frontend origin must be allowed by the backend's `CORS_ORIGINS` setting.

## Available Scripts

| Command | Purpose |
|---|---|
| `npm run dev` | Start the Vite development server |
| `npm run build` | Run TypeScript checks and create a production build |
| `npm run preview` | Preview the production build locally |
| `npm run lint` | Run ESLint against the source |

## Application Areas

The frontend includes research workflows, agent progress updates, lead lists and detail views, analysis, lead comparison, outreach drafts, and subscription-related interface pages.

## Data and Environment Notes

- The frontend communicates with the FastAPI backend; Gemini and OpenStreetMap credentials belong on the backend only.
- Files under `src/mocks/` are reference fixtures for development and should not be treated as verified live results.
- Display the backend's `LIVE` or `SIMULATED` data mode clearly. Sample records must not be described as actual businesses.
- Do not commit local `.env` files or secret values.

For backend setup, API endpoints, and the agent workflow, see the [root project README](../README.md) and [Frontend Integration Guide](../docs/frontend-integration.md).
