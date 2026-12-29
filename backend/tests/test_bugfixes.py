import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings as settings_mod
from app.db.database import init_db


class _TempDbMixin:
    """Isolate every test class in its own temporary SQLite database with no real network/Gemini calls."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self._db_file = Path(self._tmpdir.name) / "test_opptrix.db"
        self._orig_env = os.environ.get("DB_PATH")
        self._orig_key = os.environ.get("GEMINI_API_KEY")
        os.environ["DB_PATH"] = str(self._db_file)
        os.environ["GEMINI_API_KEY"] = ""
        settings_mod.get_settings.cache_clear()
        init_db()

    def tearDown(self) -> None:
        if self._orig_env is None:
            os.environ.pop("DB_PATH", None)
        else:
            os.environ["DB_PATH"] = self._orig_env
        if self._orig_key is None:
            os.environ.pop("GEMINI_API_KEY", None)
        else:
            os.environ["GEMINI_API_KEY"] = self._orig_key
        settings_mod.get_settings.cache_clear()
        self._tmpdir.cleanup()


class TestBugFixes(_TempDbMixin, unittest.TestCase):
    def setUp(self) -> None:
        super().setUp()
        # These endpoint regression tests use a test-only identity. A NULL
        # customer_id keeps their legacy fixture rows readable; production
        # requests always resolve a real customer_id from the authenticated DB user.
        from app.auth.dependencies import get_current_user
        from app.main import app

        app.dependency_overrides[get_current_user] = lambda: {
            "id": "test-account",
            "username": "test-account",
            "email": "test-account@example.test",
            "customer_id": None,
            "is_active": 1,
        }
        self.addCleanup(app.dependency_overrides.pop, get_current_user, None)

    def test_bug1_office_company_whole_word_match(self) -> None:
        """Bug 1: office=company must get 0 type points for 'Family hospitals' and 'Small clinics with a website'."""
        from app.agents.scoring import score_single_lead
        from app.config.settings import get_industry_by_id

        cfg = get_industry_by_id("it")
        assert cfg is not None
        lead = {
            "id": "b1-lead",
            "search_id": "b1-search",
            "name": "Example Corp Office",
            "industry": "it",
            "location": "Chennai",
            "address": "1 Tech Rd",
            "website": "Not available",
            "phone": "Not available",
            "email": "Not available",
            "source_name": "OpenStreetMap",
            "source_url": "https://www.openstreetmap.org/node/101",
            "data_mode": "LIVE",
            "observed_size": "Unverified",
            "raw_tags": {"office": "company"},
        }
        for icp in ("Family hospitals", "Small clinics with a website"):
            scored = score_single_lead(lead, cfg, "seo audit", icp, skip_live_website_checks=True)
            pf = next(r for r in scored["score_receipt"] if r["criterion"] == "customer_profile_fit")
            self.assertEqual(pf["points_awarded"], 0, f"Expected 0 type points for ICP '{icp}', got {pf}")

    def test_bug2_unrelated_service_returns_no_check_available(self) -> None:
        """Bug 2: unrelated service with no matching check gives 0, unverified, and exact reason."""
        from app.agents.scoring import _select_checks_for_service, score_single_lead
        from app.config.settings import get_industry_by_id

        cfg = get_industry_by_id("healthcare")
        assert cfg is not None
        self.assertEqual(_select_checks_for_service(cfg, "medical waste disposal pickup"), [])

        lead = {
            "id": "b2-lead",
            "search_id": "b2-search",
            "name": "Example Clinic",
            "industry": "healthcare",
            "location": "Chennai",
            "address": "2 Main St",
            "website": "https://example-clinic.test",
            "phone": "Not available",
            "email": "Not available",
            "source_name": "OpenStreetMap",
            "source_url": "https://www.openstreetmap.org/node/102",
            "data_mode": "LIVE",
            "observed_size": "Unverified",
            "raw_tags": {"amenity": "clinic"},
        }
        with patch("app.agents.scoring._fetch_homepage_cached") as mock_fetch:
            scored = score_single_lead(
                lead,
                cfg,
                "medical waste disposal pickup",
                "Small clinics",
                skip_live_website_checks=False,
            )
            mock_fetch.assert_not_called()

        ev = next(r for r in scored["score_receipt"] if r["criterion"] == "evidence_of_need")
        self.assertEqual(ev["points_awarded"], 0)
        self.assertEqual(ev["verification_status"], "unverified")
        self.assertEqual(ev["reason"], "No check available for this service")

    def test_bug3_email_text_never_leaks_internal_strings(self) -> None:
        """Bug 3: forced Gemini failure in en & ta keeps source='template', logs error, and writes clean email text."""
        from app.agents.outreach import generate_draft_for_lead
        from app.db.repository import create_search, upsert_lead

        create_search(
            "b3-search", "healthcare", "Chennai", "Chennai", "demo",
            "Online appointment booking & automated reminders", "Small clinics",
            "SIMULATED", "Demo", status="COMPLETED",
        )
        lead = {
            "id": "b3-lead",
            "search_id": "b3-search",
            "name": "Marigold Grove Clinic",
            "industry": "healthcare",
            "location": "Chennai",
            "source_name": "Simulated Demo Dataset",
            "data_mode": "SIMULATED",
            "missing_fields": ["phone"],
            "opportunities": [
                {
                    "title": "Online booking",
                    "detail": "Booking flow",
                    "evidence_quote": "Simulated observation: Homepage check (+35); not observed on homepage",
                    "source_url": "https://marigold.example",
                    "verification_status": "simulated",
                }
            ],
        }
        upsert_lead(lead)

        fake_error_msg = "APIError: SECRET_INTERNAL_FAILURE_429_QUOTA"
        os.environ["GEMINI_API_KEY"] = "fake-test-key"
        settings_mod.get_settings.cache_clear()

        forbidden = [
            "template draft",
            "template fallback",
            "மாதிரி வரைவு",
            "simulated observation",
            "SECRET_INTERNAL_FAILURE",
            "APIError",
            "GEMINI_API_KEY",
            "+35",
            "pts",
        ]
        with patch("google.genai.Client", side_effect=RuntimeError(fake_error_msg)):
            for lang in ("en", "ta"):
                draft, err = generate_draft_for_lead(
                    lead, "Online appointment booking & automated reminders", language=lang
                )
                self.assertEqual(draft["source"], "template")
                self.assertIn("SECRET_INTERNAL_FAILURE", err or "")
                combined = f"{draft['subject']}\n{draft['body']}".lower()
                for bad in forbidden:
                    self.assertNotIn(bad.lower(), combined, f"Forbidden text '{bad}' leaked in {lang} draft: {combined}")

    def test_bug4_gemini_validation_and_safe_stored_read(self) -> None:
        """Bug 4: invalid Gemini opportunities dropped; source_url/status come from score_receipt; GET /leads/{id} never 500s."""
        from fastapi.testclient import TestClient
        from app.agents.analysis import run_analysis
        from app.db.database import get_connection
        from app.db.repository import create_search, upsert_lead
        from app.main import app

        lead = {
            "id": "b4-lead",
            "search_id": "b4-search",
            "name": "Validated Clinic",
            "industry": "healthcare",
            "location": "Chennai",
            "website": "https://clinic.example",
            "phone": "Not available",
            "email": "hi@clinic.example",
            "source_name": "OpenStreetMap",
            "source_url": "https://www.openstreetmap.org/node/404",
            "data_mode": "LIVE",
            "observed_size": "Unverified",
            "missing_fields": ["phone"],
            "score_total": 52,
            "score_tier": "Medium",
            "score_receipt": [
                {
                    "criterion": "evidence_of_need",
                    "label": "Evidence of Need",
                    "points_awarded": 25,
                    "max_points": 40,
                    "verification_status": "verified",
                    "reason": "Booking marker not observed on homepage",
                    "evidence_refs": [
                        {
                            "label": "Homepage check",
                            "url": "https://real-receipt-url.test",
                            "field": "website",
                            "verification_status": "verified",
                        }
                    ],
                }
            ],
        }
        fake_gemini_payload = [
            {
                "id": "b4-lead",
                "analysis_summary": "Verified check summary.",
                "opportunities": [
                    {
                        "title": "Online booking",
                        "detail": "Add scheduling.",
                        "evidence_quote": "Booking marker not observed on homepage",
                        "source_url": "https://hallucinated-url.evil",
                        "verification_status": "BOGUS_STATUS",
                    },
                    {"title": "Missing required fields"},  # invalid
                    "not-even-a-dict",  # invalid
                ],
            }
        ]
        with patch("app.agents.analysis._call_gemini_batch", return_value=(fake_gemini_payload, False, None)):
            out = run_analysis(
                {
                    "search_id": "b4-search",
                    "service_offered": "online booking",
                    "ideal_customer": "clinics",
                    "scored_leads": [lead],
                    "agent_events": [],
                    "errors": [],
                }
            )
        analyzed = out["analyzed_leads"][0]
        self.assertEqual(len(analyzed["opportunities"]), 1)
        opp = analyzed["opportunities"][0]
        self.assertEqual(opp["source_url"], "https://real-receipt-url.test")
        self.assertEqual(opp["verification_status"], "verified")

        # Also verify invalid stored data in SQLite never causes GET /api/leads/{id} to return 500
        create_search("b4-search", "healthcare", "Chennai", "Chennai", "demo", "booking", "clinics", "LIVE", "OSM", status="COMPLETED")
        upsert_lead(analyzed)
        with get_connection() as conn:
            conn.execute(
                "UPDATE leads SET opportunities_json = ? WHERE id = ?",
                ('[{"title": "broken"}, "bad", {"title": "ok", "detail": "d", "evidence_quote": "q", "source_url": "u", "verification_status": "INVALID"}]', "b4-lead"),
            )
        with TestClient(app) as client:
            res = client.get("/api/leads/b4-lead")
            self.assertEqual(res.status_code, 200, res.text)
            self.assertEqual(res.json()["opportunities"], [])

    def test_bug5_generate_blocks_overwrite_of_edited_draft(self) -> None:
        """Bug 5: POST /drafts/generate returns 409 if is_edited=true unless overwrite=true."""
        from fastapi.testclient import TestClient
        from app.db.repository import create_search, upsert_lead
        from app.main import app

        create_search("b5-search", "healthcare", "Chennai", "Chennai", "demo", "booking", "clinics", "SIMULATED", "Demo", status="COMPLETED")
        upsert_lead(
            {
                "id": "b5-lead",
                "search_id": "b5-search",
                "name": "Edited Draft Clinic",
                "industry": "healthcare",
                "location": "Chennai",
                "source_name": "Simulated Demo Dataset",
                "data_mode": "SIMULATED",
            }
        )
        with TestClient(app) as client:
            # 1. Save a manually edited draft
            put_res = client.put(
                "/api/leads/b5-lead/drafts/en",
                json={"subject": "My Custom Subject", "body": "My custom edited body."},
            )
            self.assertEqual(put_res.status_code, 200, put_res.text)
            self.assertTrue(put_res.json()["is_edited"])

            # 2. Generate WITHOUT overwrite -> must return 409 Conflict
            conflict_res = client.post(
                "/api/leads/b5-lead/drafts/generate",
                json={"language": "en", "tone": "consultative"},
            )
            self.assertEqual(conflict_res.status_code, 409, conflict_res.text)

            # Confirm edited text was preserved
            drafts_res = client.get("/api/leads/b5-lead/drafts")
            self.assertEqual(drafts_res.json()[0]["subject"], "My Custom Subject")

            # 3. Generate WITH overwrite=true -> succeeds and replaces draft
            ok_res = client.post(
                "/api/leads/b5-lead/drafts/generate",
                json={"language": "en", "tone": "consultative", "overwrite": True},
            )
            self.assertEqual(ok_res.status_code, 200, ok_res.text)
            self.assertFalse(ok_res.json()["is_edited"])
            self.assertNotEqual(ok_res.json()["subject"], "My Custom Subject")

    def test_stream_starts_pipeline_once_for_concurrent_clients(self) -> None:
        """Second /stream for a PENDING/RUNNING search must not start the pipeline again."""
        import threading
        import time
        from fastapi.testclient import TestClient
        from app.main import app
        from app.auth.dependencies import get_current_user
        from app.db.auth_repository import create_user
        import uuid

        suffix = uuid.uuid4().hex
        test_user = create_user(
            username=f"stream-test-{suffix}",
            email=f"stream-test-{suffix}@example.test",
            password_hash="test-only-hash",
        )
        app.dependency_overrides[get_current_user] = lambda: test_user
        self.addCleanup(app.dependency_overrides.pop, get_current_user, None)

        calls = 0
        calls_lock = threading.Lock()
        started = threading.Event()
        release = threading.Event()

        def fake_pipeline(init_state, event_callback=None):
            nonlocal calls
            with calls_lock:
                calls += 1
            if event_callback:
                event_callback({"agent_name": "research", "status": "running", "message": "step1", "payload": {}})
            started.set()
            release.wait(timeout=3)
            if event_callback:
                event_callback({"agent_name": "outreach", "status": "completed", "message": "step2", "payload": {}})
            return {
                "data_mode": "SIMULATED",
                "actual_data_location": "Chennai",
                "location_resolution": "demo",
                "source_attribution": "Demo",
                "analyzed_leads": [],
            }

        with patch("app.routers.searches.run_discovery_pipeline", side_effect=fake_pipeline):
            with TestClient(app) as client:
                sid = client.post(
                    "/api/searches",
                    json={
                        "industry": "healthcare",
                        "location": "Chennai",
                        "service_offered": "booking",
                        "ideal_customer": "clinics",
                        "force_demo": True,
                    },
                ).json()["search_id"]

                results: dict[str, str] = {}

                def consume(label: str) -> None:
                    with client.stream("GET", f"/api/searches/{sid}/stream") as resp:
                        results[label] = "".join(resp.iter_text())

                t1 = threading.Thread(target=consume, args=("c1",))
                t1.start()
                self.assertTrue(started.wait(timeout=3))

                t2 = threading.Thread(target=consume, args=("c2",))
                t2.start()
                time.sleep(0.15)
                release.set()

                t1.join(timeout=5)
                t2.join(timeout=5)

        self.assertEqual(calls, 1, f"Pipeline should run exactly once, ran {calls} times")
        self.assertIn("event: done", results["c1"])
        self.assertIn("event: done", results["c2"])
        self.assertIn("step1", results["c2"])
        self.assertIn("step2", results["c2"])

    def test_verify_evidence_url_validation(self) -> None:
        """evidence_url must be http, https, or 'Not available'; otherwise 422."""
        from fastapi.testclient import TestClient
        from app.db.repository import create_search, upsert_lead
        from app.main import app

        create_search("ev-s", "healthcare", "Chennai", "Chennai", "demo", "booking", "clinics", "LIVE", "OSM", status="COMPLETED")
        upsert_lead(
            {
                "id": "ev-l",
                "search_id": "ev-s",
                "name": "URL Test Clinic",
                "industry": "healthcare",
                "location": "Chennai",
                "source_name": "OpenStreetMap",
                "data_mode": "LIVE",
                "score_total": 0,
                "score_tier": "Low",
                "score_receipt": [
                    {
                        "criterion": "evidence_of_need",
                        "label": "Evidence of Need",
                        "points_awarded": 0,
                        "max_points": 40,
                        "verification_status": "unverified",
                        "reason": "Unverified",
                        "evidence_refs": [],
                    }
                ],
            }
        )
        with TestClient(app) as client:
            for bad_url in ("javascript:alert(1)", "ftp://example.com/a", "file:///etc/passwd", "not-a-url"):
                r = client.post(
                    "/api/leads/ev-l/verify",
                    json={"criterion": "evidence_of_need", "confirmed": True, "note": "check", "evidence_url": bad_url},
                )
                self.assertEqual(r.status_code, 422, f"Expected 422 for {bad_url}, got {r.status_code}: {r.text}")

            for good_url in ("https://clinic.example/book", "http://clinic.example", "Not available"):
                r = client.post(
                    "/api/leads/ev-l/verify",
                    json={"criterion": "evidence_of_need", "confirmed": True, "note": "check", "evidence_url": good_url},
                )
                self.assertEqual(r.status_code, 200, f"Expected 200 for {good_url}, got {r.status_code}: {r.text}")

    def test_csv_export_utf8_bom_and_formula_escaping(self) -> None:
        """CSV export starts with UTF-8 BOM and prefixes = + - @ cells with apostrophe."""
        from fastapi.testclient import TestClient
        from app.db.repository import create_search, upsert_lead
        from app.main import app

        create_search("csv-s", "healthcare", "Chennai", "Chennai", "demo", "booking", "clinics", "SIMULATED", "Demo", status="COMPLETED")
        upsert_lead(
            {
                "id": "csv-l",
                "search_id": "csv-s",
                "name": "=cmd|' /C calc'!A0",
                "industry": "healthcare",
                "location": "+Chennai",
                "address": "-12 Main Rd",
                "email": "@evil@example.com",
                "source_name": "Simulated Demo Dataset",
                "data_mode": "SIMULATED",
            }
        )
        with TestClient(app) as client:
            res = client.get("/api/leads/export.csv", params={"search_id": "csv-s"})
            self.assertEqual(res.status_code, 200)
            self.assertTrue(res.content.startswith(b"\xef\xbb\xbf"), "CSV must start with UTF-8 BOM")
            text = res.content.decode("utf-8-sig")
            self.assertIn("'=cmd|' /C calc'!A0", text)
            self.assertIn("'+Chennai", text)
            self.assertIn("'-12 Main Rd", text)
            self.assertIn("'@evil@example.com", text)


if __name__ == "__main__":
    unittest.main()
