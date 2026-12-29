# OPPTRIX AI frontend

## Run (two PowerShell windows)

Backend, from the project folder:

    cd backend
    .\.venv\Scripts\Activate.ps1
    uvicorn app.main:app --port 8000

Frontend, from the project folder (needs Node.js 20 or newer):

    cd frontend
    npm install
    npm run dev

Open http://localhost:5173

## Check
    npm run build
    npm run lint

## Limits
- Tested with simulated data and template drafts; try a live search with your Gemini key.
- To test on a phone: set VITE_API_BASE_URL to the laptop's LAN IP, add the phone's page
  address to CORS_ORIGINS in backend/.env, and start both servers with --host.
  Installing as an app needs HTTPS.
- The files in src/mocks are kept for reference; the app calls the real API.
