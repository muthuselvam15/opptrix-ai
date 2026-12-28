import asyncio
import json
import logging
import threading
import uuid
from typing import Any, AsyncIterator

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from app.agents.graph import run_discovery_pipeline
from app.config.settings import get_industry_by_id
from app.db.repository import (
    add_agent_event,
    create_search,
    delete_search,
    get_search,
    list_agent_events,
    list_leads,
    list_searches,
    update_search,
    upsert_lead,
)
from app.schemas.models import (
    SearchAcceptedResponse,
    SearchCreateRequest,
    SearchDetailResponse,
    SearchSummary,
)

logger = logging.getLogger("opptrix.searches")
router = APIRouter(prefix="/api/searches", tags=["searches"])

# Keep transient in-memory request params for streaming runs
_PENDING_REQUESTS: dict[str, dict[str, Any]] = {}


def _persist_pipeline_result(search_id: str, final_state: dict[str, Any]) -> None:
    leads = final_state.get("analyzed_leads") or final_state.get("scored_leads") or []
    for lead in leads:
        upsert_lead(lead)
    update_search(
        search_id,
        actual_data_location=final_state.get("actual_data_location", "Unknown"),
        location_resolution=final_state.get("location_resolution", ""),
        data_mode=final_state.get("data_mode", "SIMULATED"),
        source_attribution=final_state.get("source_attribution", "Simulated Demo Dataset"),
        fallback_reason=final_state.get("fallback_reason"),
        fallback_notice=final_state.get("fallback_notice"),
        total_leads=len(leads),
        status="COMPLETED",
    )


@router.post("", response_model=SearchAcceptedResponse, status_code=status.HTTP_202_ACCEPTED)
def start_search(req: SearchCreateRequest) -> SearchAcceptedResponse:
    if not get_industry_by_id(req.industry):
        raise HTTPException(
            status_code=400,
            detail=f"Unknown industry '{req.industry}'. Check GET /api/config/industries.",
        )
    search_id = str(uuid.uuid4())
    create_search(
        search_id=search_id,
        industry=req.industry.strip().lower(),
        requested_location=req.location.strip(),
        actual_data_location=req.location.strip(),
        location_resolution="Pending geocoding / research...",
        service_offered=req.service_offered.strip(),
        ideal_customer=req.ideal_customer.strip(),
        data_mode="SIMULATED" if req.force_demo else "LIVE",
        source_attribution="Pending...",
        status="PENDING",
    )
    _PENDING_REQUESTS[search_id] = {
        "search_id": search_id,
        "industry": req.industry.strip().lower(),
        "requested_location": req.location.strip(),
        "service_offered": req.service_offered.strip(),
        "ideal_customer": req.ideal_customer.strip(),
        "force_demo": req.force_demo,
    }
    return SearchAcceptedResponse(
        search_id=search_id,
        status="PENDING",
        stream_url=f"/api/searches/{search_id}/stream",
    )


@router.get("/{search_id}/stream")
async def stream_search(search_id: str) -> StreamingResponse:
    search = get_search(search_id)
    if not search:
        raise HTTPException(status_code=404, detail="Search not found.")

    async def event_generator() -> AsyncIterator[str]:
        # If already completed, replay persisted agent events
        if search["status"] == "COMPLETED" and search_id not in _PENDING_REQUESTS:
            for ev in list_agent_events(search_id):
                yield f"event: agent_event\ndata: {json.dumps(ev)}\n\n"
            done_payload = {
                "search_id": search_id,
                "data_mode": search["data_mode"],
                "actual_data_location": search["actual_data_location"],
                "fallback_notice": search["fallback_notice"],
                "total_leads": search["total_leads"],
            }
            yield f"event: done\ndata: {json.dumps(done_payload)}\n\n"
            return

        init_state = _PENDING_REQUESTS.pop(search_id, None) or {
            "search_id": search_id,
            "industry": search["industry"],
            "requested_location": search["requested_location"],
            "service_offered": search["service_offered"],
            "ideal_customer": search["ideal_customer"],
            "force_demo": search["data_mode"] == "SIMULATED",
        }
        update_search(search_id, status="RUNNING")

        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        def on_event(ev: dict[str, Any]) -> None:
            saved = add_agent_event(
                search_id=search_id,
                agent_name=ev["agent_name"],
                status=ev["status"],
                message=ev["message"],
                payload=ev.get("payload", {}),
            )
            loop.call_soon_threadsafe(queue.put_nowait, {"type": "agent_event", "data": saved})

        def worker() -> None:
            try:
                final_state = run_discovery_pipeline(init_state, event_callback=on_event)
                _persist_pipeline_result(search_id, final_state)
                updated = get_search(search_id) or search
                loop.call_soon_threadsafe(
                    queue.put_nowait,
                    {
                        "type": "done",
                        "data": {
                            "search_id": search_id,
                            "data_mode": updated["data_mode"],
                            "actual_data_location": updated["actual_data_location"],
                            "fallback_notice": updated["fallback_notice"],
                            "total_leads": updated["total_leads"],
                        },
                    },
                )
            except Exception as exc:
                logger.exception("Search pipeline failed (search_id=%s): %s", search_id, exc)
                update_search(search_id, status="FAILED", fallback_reason=str(exc))
                err_ev = add_agent_event(search_id, "research", "error", f"Pipeline error: {exc}")
                loop.call_soon_threadsafe(queue.put_nowait, {"type": "agent_event", "data": err_ev})
                loop.call_soon_threadsafe(
                    queue.put_nowait,
                    {"type": "error", "data": {"search_id": search_id, "message": str(exc)}},
                )
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, None)

        threading.Thread(target=worker, daemon=True).start()

        while True:
            item = await queue.get()
            if item is None:
                break
            yield f"event: {item['type']}\ndata: {json.dumps(item['data'])}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("", response_model=list[SearchSummary])
def get_searches(limit: int = Query(default=50, ge=1, le=200)) -> list[SearchSummary]:
    return [SearchSummary(**s) for s in list_searches(limit=limit)]


@router.get("/{search_id}", response_model=SearchDetailResponse)
def get_search_detail(search_id: str) -> SearchDetailResponse:
    search = get_search(search_id)
    if not search:
        raise HTTPException(status_code=404, detail="Search not found.")
    events = list_agent_events(search_id)
    leads = list_leads(search_id=search_id)
    return SearchDetailResponse(**search, agent_events=events, leads=leads)


@router.delete("/{search_id}")
def remove_search(search_id: str) -> dict[str, bool]:
    deleted = delete_search(search_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Search not found.")
    _PENDING_REQUESTS.pop(search_id, None)
    return {"deleted": True}
