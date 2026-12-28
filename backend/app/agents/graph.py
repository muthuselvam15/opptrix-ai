from typing import Any, Callable, Optional

from langgraph.graph import END, StateGraph

from app.agents.analysis import run_analysis
from app.agents.extraction import run_extraction
from app.agents.outreach import run_outreach_ready
from app.agents.research import run_research
from app.agents.scoring import run_scoring
from app.agents.state import DiscoveryState


def build_discovery_graph():
    graph = StateGraph(DiscoveryState)
    graph.add_node("research", run_research)
    graph.add_node("extraction", run_extraction)
    graph.add_node("scoring", run_scoring)
    graph.add_node("analysis", run_analysis)
    graph.add_node("outreach", run_outreach_ready)

    graph.set_entry_point("research")
    graph.add_edge("research", "extraction")
    graph.add_edge("extraction", "scoring")
    graph.add_edge("scoring", "analysis")
    graph.add_edge("analysis", "outreach")
    graph.add_edge("outreach", END)
    return graph.compile()


DISCOVERY_GRAPH = build_discovery_graph()


def run_discovery_pipeline(
    initial_state: dict[str, Any],
    event_callback: Optional[Callable[[dict[str, Any]], None]] = None,
) -> dict[str, Any]:
    state = dict(initial_state)
    state.setdefault("agent_events", [])
    state.setdefault("errors", [])
    state["event_callback"] = event_callback
    final_state = DISCOVERY_GRAPH.invoke(state)
    return final_state
