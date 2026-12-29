import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.agents.analysis import _call_gemini_batch
from app.agents.research import _query_overpass_with_failover


class _TemporaryGeminiError(Exception):
    def __init__(self, status_code: int) -> None:
        super().__init__(f"temporary HTTP {status_code}")
        self.status_code = status_code


class OverpassFailoverTests(unittest.TestCase):
    def test_uses_fallback_when_primary_endpoint_fails(self) -> None:
        with patch(
            "app.agents.research._cached_post_json",
            side_effect=[OSError("primary network unreachable"), ({"elements": [{"id": 1}]}, False)],
        ) as request:
            data, cached, endpoint = _query_overpass_with_failover(
                primary_url="https://primary.example/api/interpreter",
                fallback_urls=["https://fallback.example/api/interpreter"],
                data={"data": "[out:json];"},
                headers={"User-Agent": "test"},
                timeout=2,
                ttl=60,
            )
        self.assertEqual(data["elements"][0]["id"], 1)
        self.assertFalse(cached)
        self.assertEqual(endpoint, "https://fallback.example/api/interpreter")
        self.assertEqual(request.call_count, 2)


class GeminiRetryTests(unittest.TestCase):
    def _lead(self) -> dict:
        return {
            "id": "lead-1",
            "name": "Test Clinic",
            "data_mode": "LIVE",
            "location": "Chennai",
            "website": "https://clinic.example",
            "phone": "Not available",
            "email": "Not available",
            "observed_size": "Unverified",
            "missing_fields": [],
            "score_total": 45,
            "score_receipt": [],
        }

    def test_retries_transient_503_and_succeeds(self) -> None:
        response = SimpleNamespace(
            text='[{"id":"lead-1","analysis_summary":"Verified response","opportunities":[]}]'
        )
        models = SimpleNamespace(
            generate_content=unittest.mock.Mock(
                side_effect=[_TemporaryGeminiError(503), response]
            )
        )
        client = SimpleNamespace(models=models)
        settings = SimpleNamespace(
            gemini_api_key="test-key",
            gemini_model="gemini-test",
        )

        with (
            patch("app.agents.analysis.get_settings", return_value=settings),
            patch("app.agents.analysis.create_gemini_client", return_value=client),
            patch("app.agents.analysis.get_llm_cache", return_value=None),
            patch("app.agents.analysis.set_llm_cache") as cache_write,
            patch("app.agents.analysis.time.sleep") as sleep,
        ):
            results, cache_hit, error = _call_gemini_batch(
                [self._lead()],
                "online booking",
                "independent clinics",
            )

        self.assertFalse(cache_hit)
        self.assertIsNone(error)
        self.assertEqual(results[0]["id"], "lead-1")
        self.assertEqual(models.generate_content.call_count, 2)
        sleep.assert_called_once_with(1)
        cache_write.assert_called_once()

    def test_does_not_retry_non_transient_errors(self) -> None:
        models = SimpleNamespace(
            generate_content=unittest.mock.Mock(
                side_effect=_TemporaryGeminiError(400)
            )
        )
        client = SimpleNamespace(models=models)
        settings = SimpleNamespace(
            gemini_api_key="test-key",
            gemini_model="gemini-test",
        )

        with (
            patch("app.agents.analysis.get_settings", return_value=settings),
            patch("app.agents.analysis.create_gemini_client", return_value=client),
            patch("app.agents.analysis.get_llm_cache", return_value=None),
            patch("app.agents.analysis.time.sleep") as sleep,
        ):
            results, cache_hit, error = _call_gemini_batch(
                [self._lead()],
                "online booking",
                "independent clinics",
            )

        self.assertIsNone(results)
        self.assertFalse(cache_hit)
        self.assertIn("temporary HTTP 400", error)
        self.assertEqual(models.generate_content.call_count, 1)
        sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
