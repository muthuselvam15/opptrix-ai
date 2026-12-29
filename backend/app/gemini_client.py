"""Shared Google Gen AI client configuration for bounded transient-error retries."""

from __future__ import annotations


def create_gemini_client(api_key: str):
    """Create a Gemini client with a bounded exponential-backoff retry policy."""
    from google import genai
    from google.genai import types

    try:
        retry_options = types.HttpRetryOptions(
            initial_delay=1.0,
            attempts=3,
            exp_base=2.0,
            max_delay=4.0,
            jitter=1.0,
            http_status_codes=[408, 429, 500, 502, 503, 504],
        )
        http_options = types.HttpOptions(
            retry_options=retry_options,
            timeout=90_000,
        )
    except AttributeError:
        # Compatibility with older google-genai SDKs: retain the SDK's built-in policy.
        return genai.Client(api_key=api_key)

    return genai.Client(api_key=api_key, http_options=http_options)
