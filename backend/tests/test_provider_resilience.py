import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.agents.research import _query_overpass_with_failover
from app.config.settings import Settings
from app.gemini_client import create_gemini_client


class TestProviderResilience(unittest.TestCase):
    def test_overpass_uses_fallback_when_primary_fails(self) -> None:
        primary = "https://overpass-api.de/api/interpreter"
        fallback = "https://overpass.private.coffee/api/interpreter"
        result_data = {"elements": [{"id": 1}]}

        with patch(
            "app.agents.research._cached_post_json",
            side_effect=[
                RuntimeError("primary network unreachable"),
                (result_data, False),
            ],
        ) as request:
            data, cached, selected = _query_overpass_with_failover(
                primary_url=primary,
                fallback_urls=[fallback, fallback],
                data={"data": "[out:json];"},
                headers={"User-Agent": "OPPTRIX-test"},
                timeout=3,
                ttl=60,
            )

        self.assertEqual(data, result_data)
        self.assertFalse(cached)
        self.assertEqual(selected, fallback)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args_list[0].args[0], primary)
        self.assertEqual(request.call_args_list[1].args[0], fallback)

    def test_overpass_reports_all_endpoint_failures(self) -> None:
        primary = "https://overpass-api.de/api/interpreter"
        fallback = "https://overpass.private.coffee/api/interpreter"

        with patch(
            "app.agents.research._cached_post_json",
            side_effect=RuntimeError("network unreachable"),
        ):
            with self.assertRaisesRegex(RuntimeError, "All configured Overpass endpoints failed") as ctx:
                _query_overpass_with_failover(
                    primary_url=primary,
                    fallback_urls=[fallback],
                    data={"data": "[out:json];"},
                    headers={},
                    timeout=3,
                    ttl=60,
                )

        self.assertIn(primary, str(ctx.exception))
        self.assertIn(fallback, str(ctx.exception))

    def test_overpass_settings_expose_unique_https_fallbacks(self) -> None:
        settings = Settings(
            overpass_url="https://overpass-api.de/api/interpreter",
            overpass_fallback_urls=(
                "https://overpass.private.coffee/api/interpreter,"
                "https://overpass.private.coffee/api/interpreter,"
                "http://insecure.example/api/interpreter"
            ),
        )
        self.assertEqual(
            settings.overpass_fallback_url_list,
            ["https://overpass.private.coffee/api/interpreter"],
        )

    def test_gemini_client_uses_bounded_transient_retry_policy(self) -> None:
        with patch("google.genai.Client") as client_constructor:
            create_gemini_client("test-api-key")

        client_constructor.assert_called_once()
        options = client_constructor.call_args.kwargs["http_options"]
        retry = options.retry_options
        self.assertEqual(retry.attempts, 3)
        self.assertEqual(retry.initial_delay, 1.0)
        self.assertEqual(retry.max_delay, 4.0)
        self.assertEqual(
            set(retry.http_status_codes),
            {408, 429, 500, 502, 503, 504},
        )
        self.assertEqual(options.timeout, 90_000)


if __name__ == "__main__":
    unittest.main()
