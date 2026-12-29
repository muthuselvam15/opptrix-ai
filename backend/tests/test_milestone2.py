import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.agents.extraction import run_extraction
from app.agents.research import run_research
from app.agents.scoring import score_single_lead
from app.agents.analysis import run_analysis
from app.agents.outreach import generate_draft_for_lead
from app.config.settings import get_industry_by_id
from app.db.database import init_db


class TestMilestone2Pipeline(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        init_db()

    def test_scoring_is_deterministic(self) -> None:
        cfg = get_industry_by_id("healthcare")
        assert cfg is not None

        lead = {
            "id": "det-1",
            "search_id": "s1",
            "name": "Test Clinic",
            "industry": "healthcare",
            "location": "Chennai",
            "address": "10 Sample St",
            "website": "https://test-clinic.example",
            "phone": "Not available",
            "email": "hi@test-clinic.example",
            "source_name": "Simulated Demo Dataset",
            "source_url": "https://test-clinic.example",
            "data_mode": "SIMULATED",
            "observed_size": "4 doctors (sample note)",
            "raw_tags": {
                "observed_need_signal": "No online booking link observed (simulated check)",
                "observed_need_source": "https://test-clinic.example",
            },
        }

        r1 = score_single_lead(
            lead, cfg, "online appointment booking", "2+ doctors with website"
        )
        r2 = score_single_lead(
            lead, cfg, "online appointment booking", "2+ doctors with website"
        )

        self.assertEqual(r1["score_total"], r2["score_total"])
        self.assertEqual(r1["score_tier"], r2["score_tier"])
        self.assertEqual(r1["score_receipt"], r2["score_receipt"])
        self.assertEqual(r1["score_tier"], "High")

    def test_missing_osm_tag_gives_zero_evidence_and_fit_points(self) -> None:
        cfg = get_industry_by_id("healthcare")
        assert cfg is not None

        raw_state = {
            "search_id": "test-missing",
            "industry": "healthcare",
            "data_mode": "LIVE",
            "raw_records": [
                {
                    "id": "osm-node-1",
                    "name": "Bare OSM Clinic",
                    "industry": "healthcare",
                    "city": "Chennai",
                    "tags": {
                        "amenity": "clinic",
                        "name": "Bare OSM Clinic",
                    },
                    "source_name": "OpenStreetMap (Overpass API)",
                    "source_url": "https://www.openstreetmap.org/node/1",
                }
            ],
            "agent_events": [],
        }

        extracted = run_extraction(raw_state)["extracted_leads"][0]

        scored = score_single_lead(
            extracted,
            cfg,
            "online appointment booking",
            "2+ doctors",
        )

        receipt = {
            item["criterion"]: item
            for item in scored["score_receipt"]
        }

        self.assertEqual(
            receipt["evidence_of_need"]["points_awarded"], 0
        )
        self.assertEqual(
            receipt["evidence_of_need"]["verification_status"],
            "unverified",
        )
        self.assertIn(
            "Unverified",
            receipt["customer_profile_fit"]["reason"],
        )
        self.assertEqual(
            receipt["customer_profile_fit"]["points_awarded"], 0
        )
        self.assertIn(
            "does not match",
            receipt["customer_profile_fit"]["reason"],
        )
        self.assertEqual(
            receipt["public_contact"]["points_awarded"], 0
        )
        self.assertEqual(scored["score_tier"], "Low")

    def test_fallback_works_on_live_api_error(self) -> None:
        state = {
            "search_id": "test-fb",
            "industry": "retail",
            "requested_location": "Chennai",
            "service_offered": "digital catalog",
            "ideal_customer": "independent stores",
            "force_demo": False,
            "agent_events": [],
        }

        with patch(
            "app.agents.research._cached_get_json",
            side_effect=RuntimeError("Overpass timeout test"),
        ):
            out = run_research(state)

        self.assertEqual(out["data_mode"], "SIMULATED")
        self.assertEqual(out["actual_data_location"], "Chennai")
        self.assertGreaterEqual(len(out["raw_records"]), 5)
        self.assertIn("Overpass timeout test", out["fallback_reason"])

    def test_non_chennai_location_never_relabels_sample_records(self) -> None:
        state = {
            "search_id": "test-madurai",
            "industry": "it",
            "requested_location": "Madurai",
            "service_offered": "SEO audit",
            "ideal_customer": "10+ staff",
            "force_demo": True,
            "agent_events": [],
        }

        out = run_research(state)

        self.assertEqual(out["data_mode"], "SIMULATED")
        self.assertEqual(out["actual_data_location"], "Chennai")
        self.assertIn("Madurai", out["fallback_notice"])
        self.assertIn("Chennai", out["fallback_notice"])

        extracted = run_extraction(out)["extracted_leads"]

        self.assertGreater(len(extracted), 0)

        for lead in extracted:
            self.assertEqual(
                lead["location"],
                "Chennai",
                "Sample lead must NOT be relabeled as Madurai!",
            )

    def test_gemini_missing_key_uses_labelled_template_fallback(self) -> None:
        state = {
            "search_id": "test-gem",
            "industry": "healthcare",
            "service_offered": "online booking",
            "ideal_customer": "2+ doctors",
            "scored_leads": [
                {
                    "id": "lead-tpl-1",
                    "search_id": "test-gem",
                    "name": "Fallback Test Clinic",
                    "industry": "healthcare",
                    "location": "Chennai",
                    "address": "1 Sample Rd",
                    "website": "https://fallback.example",
                    "phone": "Not available",
                    "email": "hi@fallback.example",
                    "source_name": "Simulated Demo Dataset",
                    "source_url": "https://fallback.example",
                    "data_mode": "SIMULATED",
                    "observed_size": "Unverified",
                    "score_total": 45,
                    "score_tier": "Medium",
                    "missing_fields": ["phone"],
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
            ],
            "agent_events": [],
            "errors": [],
        }

        from types import SimpleNamespace

        missing_gemini_key = SimpleNamespace(
            gemini_api_key="",
            gemini_model="gemini-3.6-flash",
        )

        with patch(
            "app.agents.analysis.get_settings",
            return_value=missing_gemini_key,
        ):
            out = run_analysis(state)
        analyzed = out["analyzed_leads"][0]

        self.assertEqual(analyzed["analysis_source"], "template")
        self.assertTrue(
            any("template fallback" in e.lower() for e in out["errors"])
        )

        from app.db.repository import (
            create_search,
            delete_search,
            upsert_lead,
        )

        delete_search("test-gem")

        try:
            create_search(
                "test-gem",
                "healthcare",
                "Chennai",
                "Chennai",
                "demo",
                "online booking",
                "2+ doctors",
                "SIMULATED",
                "Demo",
                status="COMPLETED",
            )

            upsert_lead(analyzed)

            with patch(
                "app.agents.outreach.get_settings",
                return_value=missing_gemini_key,
            ):
                draft, err = generate_draft_for_lead(
                    analyzed,
                    "online booking",
                    language="en",
                )

            self.assertEqual(draft["source"], "template")
            self.assertIsNotNone(err)

        finally:
            delete_search("test-gem")

    def test_smb_filter_excludes_large_chains_and_tags_stale_data(self) -> None:
        from app.agents.research import (
            _is_smb_target,
            _match_large_company_exclusion,
        )

        self.assertTrue(
            _is_smb_target("Small independent clinics with 2+ doctors")
        )
        self.assertFalse(
            _is_smb_target("Enterprise hospital networks")
        )

        self.assertIn(
            "brand:wikidata",
            _match_large_company_exclusion(
                "Any Store",
                {"brand:wikidata": "Q12345"},
            ),
        )

        self.assertIn(
            "brand tag",
            _match_large_company_exclusion(
                "Local Mart",
                {"brand": "BigMart"},
            ),
        )

        self.assertIn(
            "large_company_exclusions",
            _match_large_company_exclusion("Wipro CDC3", {}),
        )

        self.assertIsNone(
            _match_large_company_exclusion(
                "Vasan Eye Care Hospital",
                {"amenity": "hospital"},
            )
        )

        self.assertIsNone(
            _match_large_company_exclusion(
                "Priya Neighborhood Clinic",
                {"amenity": "clinic"},
            )
        )

        ext = run_extraction(
            {
                "search_id": "test-stale",
                "industry": "healthcare",
                "data_mode": "LIVE",
                "raw_records": [
                    {
                        "id": "osm-node-9",
                        "name": "Priya Neighborhood Clinic",
                        "industry": "healthcare",
                        "city": "Chennai",
                        "tags": {
                            "amenity": "clinic",
                            "name": "Priya Neighborhood Clinic",
                        },
                        "source_name": "OpenStreetMap (Overpass API) - may be outdated",
                        "source_url": "https://www.openstreetmap.org/node/9",
                        "data_freshness_note": (
                            "Source: OpenStreetMap. Listing details may be "
                            "outdated; verify directly before outreach."
                        ),
                    }
                ],
                "agent_events": [],
            }
        )["extracted_leads"][0]

        self.assertIn("outdated", ext["source_name"].lower())
        self.assertIn(
            "outdated",
            ext["raw_tags"]["data_freshness_note"].lower(),
        )
        self.assertEqual(ext["observed_size"], "Unverified")

    def test_tamil_template_subject_has_no_truncation_or_english(self) -> None:
        from app.agents.outreach import _template_draft

        draft = _template_draft(
            {
                "name": "MIOT International",
                "opportunities": [],
            },
            "Online appointment booking & automated reminders",
            language="ta",
            error_note="test",
        )

        self.assertNotIn("automated", draft["subject"].lower())
        self.assertNotIn("r ", draft["subject"].lower())
        self.assertIn("வணிக", draft["subject"])

    def test_profile_fit_scores_observed_type_but_keeps_size_unverified(self) -> None:
        cfg = get_industry_by_id("healthcare")
        assert cfg is not None

        lead = {
            "id": "pf-1",
            "search_id": "s-pf",
            "name": "Adyar Clinic",
            "industry": "healthcare",
            "location": "Chennai",
            "address": "1 Main St",
            "website": "https://adyar-clinic.example",
            "phone": "Not available",
            "email": "Not available",
            "source_name": "OpenStreetMap (Overpass API) - may be outdated",
            "source_url": "https://www.openstreetmap.org/node/42",
            "data_mode": "LIVE",
            "observed_size": "Unverified",
            "raw_tags": {
                "amenity": "clinic",
            },
        }

        scored = score_single_lead(
            lead,
            cfg,
            "online appointment booking",
            "Small independent clinics with a public website",
            skip_live_website_checks=True,
        )

        pf = next(
            item
            for item in scored["score_receipt"]
            if item["criterion"] == "customer_profile_fit"
        )

        self.assertEqual(pf["points_awarded"], 25)
        self.assertIn("Unverified", pf["reason"])

    def test_manual_verification_endpoint_recalculates_score(self) -> None:
        from fastapi.testclient import TestClient
        from app.db.repository import (
            create_search,
            delete_search,
            upsert_lead,
        )
        from app.main import app
        from app.auth.dependencies import get_current_user

        app.dependency_overrides[get_current_user] = lambda: {
            "id": "test-account",
            "username": "test-account",
            "email": "test-account@example.test",
            "customer_id": None,
            "is_active": 1,
        }
        self.addCleanup(app.dependency_overrides.pop, get_current_user, None)

        sid = "test-verify-api"
        lid = "test-verify-lead"

        delete_search(sid)

        try:
            create_search(
                sid,
                "healthcare",
                "Chennai",
                "Chennai",
                "demo",
                "booking",
                "clinics",
                "LIVE",
                "OSM",
                status="COMPLETED",
            )

            upsert_lead(
                {
                    "id": lid,
                    "search_id": sid,
                    "name": "Verify Test Clinic",
                    "industry": "healthcare",
                    "location": "Chennai",
                    "source_name": "OpenStreetMap",
                    "data_mode": "LIVE",
                    "observed_size": "Unverified",
                    "score_total": 30,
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
                        },
                        {
                            "criterion": "customer_profile_fit",
                            "label": "Customer Profile Fit",
                            "points_awarded": 15,
                            "max_points": 30,
                            "verification_status": "verified",
                            "reason": "clinic tag match",
                            "evidence_refs": [],
                        },
                        {
                            "criterion": "public_contact",
                            "label": "Public Contact",
                            "points_awarded": 10,
                            "max_points": 20,
                            "verification_status": "verified",
                            "reason": "phone",
                            "evidence_refs": [],
                        },
                        {
                            "criterion": "record_completeness",
                            "label": "Record Completeness",
                            "points_awarded": 5,
                            "max_points": 10,
                            "verification_status": "verified",
                            "reason": "2/4",
                            "evidence_refs": [],
                        },
                    ],
                }
            )

            with TestClient(app) as client:
                response = client.post(
                    f"/api/leads/{lid}/verify",
                    json={
                        "criterion": "evidence_of_need",
                        "confirmed": True,
                        "note": "Manually verified with supporting evidence",
                        "evidence_url": "https://verify.example/note",
                    },
                )

                self.assertEqual(response.status_code, 200, response.text)

                data = response.json()

                self.assertEqual(data["score_total"], 70)
                self.assertEqual(data["score_tier"], "High")

                evidence = next(
                    item
                    for item in data["score_receipt"]
                    if item["criterion"] == "evidence_of_need"
                )

                self.assertEqual(evidence["points_awarded"], 40)
                self.assertEqual(
                    evidence["verification_status"],
                    "user_verified",
                )

                response = client.post(
                    f"/api/leads/{lid}/verify",
                    json={
                        "criterion": "evidence_of_need",
                        "confirmed": True,
                        "note": "Repeated verification",
                    },
                )

                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["score_total"], 70)

                response = client.post(
                    f"/api/leads/{lid}/verify",
                    json={
                        "criterion": "evidence_of_need",
                        "confirmed": False,
                        "note": "Original evidence could not be confirmed",
                    },
                )

                self.assertEqual(response.status_code, 200, response.text)

                data = response.json()

                self.assertEqual(data["score_total"], 30)
                self.assertEqual(data["score_tier"], "Low")

                evidence = next(
                    item
                    for item in data["score_receipt"]
                    if item["criterion"] == "evidence_of_need"
                )

                self.assertEqual(evidence["points_awarded"], 0)
                self.assertEqual(
                    evidence["verification_status"],
                    "unverified",
                )
                self.assertEqual(evidence["reason"], "Unverified")

                response = client.post(
                    f"/api/leads/{lid}/verify",
                    json={
                        "criterion": "evidence_of_need",
                        "confirmed": True,
                        "note": "   ",
                    },
                )

                self.assertEqual(response.status_code, 422)

        finally:
            delete_search(sid)


if __name__ == "__main__":
    unittest.main()
