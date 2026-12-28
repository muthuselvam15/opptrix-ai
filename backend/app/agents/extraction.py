from typing import Any, Optional

MISSING = "Not available"


def _clean(value: Any) -> str:
    if value is None:
        return MISSING
    s = str(value).strip()
    return s if s else MISSING


def _build_osm_address(tags: dict[str, Any]) -> str:
    parts = [
        tags.get("addr:housenumber"),
        tags.get("addr:street"),
        tags.get("addr:suburb") or tags.get("addr:neighbourhood"),
        tags.get("addr:city"),
        tags.get("addr:postcode"),
    ]
    cleaned = [str(p).strip() for p in parts if p and str(p).strip()]
    if cleaned:
        return ", ".join(cleaned)
    return _clean(tags.get("addr:full"))


def _extract_observed_size(tags: dict[str, Any]) -> str:
    """Return observed size ONLY if explicitly listed in OSM tags; never infer."""
    for key in ("capacity", "beds", "staff", "employees", "doctors", "rooms"):
        val = tags.get(key)
        if val and str(val).strip():
            return f"{str(val).strip()} ({key} tag)"
    return "Unverified"


def run_extraction(state: dict[str, Any]) -> dict[str, Any]:
    data_mode = state.get("data_mode", "SIMULATED")
    search_id = state["search_id"]
    raw_records = state.get("raw_records", [])
    extracted: list[dict[str, Any]] = []

    def emit(status: str, message: str, payload: Optional[dict[str, Any]] = None) -> None:
        ev = {
            "search_id": search_id,
            "agent_name": "extraction",
            "status": status,
            "message": message,
            "payload": payload or {},
        }
        state.setdefault("agent_events", []).append(ev)
        cb = state.get("event_callback")
        if cb:
            cb(ev)

    emit("running", f"Normalizing {len(raw_records)} records...")

    for idx, rec in enumerate(raw_records):
        if data_mode == "LIVE" and "tags" in rec:
            tags = rec.get("tags") or {}
            address = _build_osm_address(tags)
            website = _clean(tags.get("website") or tags.get("contact:website"))
            phone = _clean(tags.get("phone") or tags.get("contact:phone"))
            email = _clean(tags.get("email") or tags.get("contact:email"))
            observed_size = _extract_observed_size(tags)
            source_name = rec.get("source_name", "OpenStreetMap (Overpass API) — may be outdated")
            source_url = _clean(rec.get("source_url"))
            raw_tags = dict(tags)
            if rec.get("data_freshness_note"):
                raw_tags["data_freshness_note"] = rec["data_freshness_note"]
            location = _clean(tags.get("addr:city") or rec.get("city"))
            lead_id = f"{search_id[:8]}-{rec.get('id', idx)}"
        else:
            # Simulated CSV row — preserve sample city verbatim!
            address = _clean(rec.get("address"))
            website = _clean(rec.get("website"))
            phone = _clean(rec.get("phone"))
            email = _clean(rec.get("email"))
            raw_size = _clean(rec.get("observed_size"))
            observed_size = raw_size if raw_size != MISSING else "Unverified"
            source_name = _clean(rec.get("source_name") or "Simulated Demo Dataset")
            source_url = _clean(rec.get("source_url"))
            raw_tags = {
                "dataset": "sample_businesses.csv",
                "observed_need_signal": _clean(rec.get("observed_need_signal")),
                "observed_need_source": _clean(rec.get("observed_need_source")),
            }
            location = _clean(rec.get("city"))
            lead_id = f"{search_id[:8]}-{rec.get('id', idx)}"

        missing_fields = [
            f
            for f, v in (
                ("address", address),
                ("website", website),
                ("phone", phone),
                ("email", email),
            )
            if v == MISSING
        ]

        extracted.append(
            {
                "id": lead_id,
                "search_id": search_id,
                "name": _clean(rec.get("name")),
                "industry": _clean(rec.get("industry") or state["industry"]).lower(),
                "location": location,
                "address": address,
                "website": website,
                "phone": phone,
                "email": email,
                "source_name": source_name,
                "source_url": source_url,
                "data_mode": data_mode,
                "observed_size": observed_size,
                "raw_tags": raw_tags,
                "missing_fields": missing_fields,
                "pipeline_stage": "New",
            }
        )

    state["extracted_leads"] = extracted
    emit(
        "completed",
        f"Normalized {len(extracted)} records; missing fields marked as 'Not available'.",
        {"count": len(extracted)},
    )
    return state
