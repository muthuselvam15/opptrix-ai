from typing import Any, Callable, Optional, TypedDict


class DiscoveryState(TypedDict, total=False):
    search_id: str
    industry: str
    requested_location: str
    actual_data_location: str
    location_resolution: str
    service_offered: str
    ideal_customer: str
    force_demo: bool
    skip_live_website_checks: bool

    data_mode: str  # "LIVE" | "SIMULATED"
    source_attribution: str
    fallback_reason: Optional[str]
    fallback_notice: Optional[str]

    raw_records: list[dict[str, Any]]
    extracted_leads: list[dict[str, Any]]
    scored_leads: list[dict[str, Any]]
    analyzed_leads: list[dict[str, Any]]

    agent_events: list[dict[str, Any]]
    errors: list[str]
    event_callback: Optional[Callable[[dict[str, Any]], None]]
