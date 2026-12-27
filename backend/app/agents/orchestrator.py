"""LangChain + LangGraph Stateful Orchestrator with IRYS Blackboard Checkpointing.

Key guarantees:
- Explicit 9-agent LangGraph `StateGraph` DAG with LangChain `RunnableLambda` nodes
- Real LangGraph `add_conditional_edges` routing directly to `END` on interruption
  or Human Approval Gate (`awaiting_approval=True`)
- Standard LangChain `RunnableConfig` tags/metadata passed into `compiled.invoke()`
- Persists a sanitized SHA-256 hash-chained IRYS Blackboard checkpoint after EVERY node
- Restores cleanly from latest persisted checkpoint WITHOUT re-executing completed agents
"""

import time
from importlib.metadata import version as pkg_version
from typing import Any, Callable, Optional

from langchain_core.runnables import RunnableConfig, RunnableLambda
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.agents import nodes
from app.agents.state import AGENT_NAMES, IncidentWorkflowState
from app.agents.tools import get_tool_catalog
from app.db.models import AgentExecution, Incident, IncidentEvent
from app.integrations.irys_adapter import irys_adapter

NODE_FUNCS: dict[str, Callable[[Session, IncidentWorkflowState], IncidentWorkflowState]] = {
    "intake_intelligence": nodes.run_intake_intelligence,
    "classification_intelligence": nodes.run_classification_intelligence,
    "diagnostic_intelligence": nodes.run_diagnostic_intelligence,
    "knowledge_intelligence": nodes.run_knowledge_intelligence,
    "correlation_intelligence": nodes.run_correlation_intelligence,
    "priority_intelligence": nodes.run_priority_intelligence,
    "ownership_intelligence": nodes.run_ownership_intelligence,
    "ticket_execution": nodes.run_ticket_execution,
    "followup_intelligence": nodes.run_followup_intelligence,
}


def _safe_version(package_name: str) -> str:
    try:
        return pkg_version(package_name)
    except Exception:
        return "unknown"


def get_stack_info() -> dict[str, str]:
    """Report actual installed versions of the FastAPI + LangChain + LangGraph stack."""
    return {
        "backend": "fastapi",
        "fastapi_version": _safe_version("fastapi"),
        "graph_orchestrator": "langgraph",
        "langgraph_version": _safe_version("langgraph"),
        "llm_framework": "langchain",
        "langchain_version": _safe_version("langchain"),
        "langchain_core_version": _safe_version("langchain-core"),
        "langchain_google_genai_version": _safe_version("langchain-google-genai"),
    }


def _make_router(next_agent: str) -> Callable[[IncidentWorkflowState], str]:
    """Conditional edge router: stop immediately at END on interrupt or approval pause."""

    def _route(state: IncidentWorkflowState) -> str:
        if state.get("interrupted") or state.get("awaiting_approval"):
            return END
        return next_agent

    return _route


def build_incident_graph(db: Session):
    """Compile the 9-agent LangGraph StateGraph with LangChain RunnableLambda nodes."""

    def make_node(agent_name: str) -> RunnableLambda:
        fn = NODE_FUNCS[agent_name]

        def _wrapped(state: IncidentWorkflowState) -> IncidentWorkflowState:
            if state.get("interrupted") or state.get("awaiting_approval"):
                return state

            completed = list(state.get("completed_agents") or [])
            if agent_name in completed:
                # Restored from checkpoint — DO NOT repeat completed work!
                idemp = f"{state['incident_id']}:{agent_name}"
                ex = db.query(AgentExecution).filter(AgentExecution.idempotency_key == idemp).first()
                if ex and ex.status == "Completed":
                    db.add(IncidentEvent(
                        incident_id=state["incident_id"],
                        event_type="agent_skipped_restored",
                        actor="orchestrator",
                        summary=f"Skipped '{agent_name}' — restored verified output from checkpoint.",
                        payload={"agent_name": agent_name},
                    ))
                    db.flush()
                return state

            updated = fn(db, state)

            # Persist checkpoint after every node completion / approval pause
            cp_status = (
                "Awaiting_Approval" if updated.get("awaiting_approval")
                else ("Interrupted" if updated.get("interrupt_after") == agent_name else updated.get("workflow_status", "Running"))
            )
            cp = irys_adapter.save_checkpoint(
                db=db,
                incident_id=updated["incident_id"],
                last_completed_agent=agent_name,
                completed_agents=list(updated.get("completed_agents") or []),
                workflow_status=cp_status,
                state_snapshot={k: v for k, v in updated.items() if k != "raw_logs"},
            )
            idemp = f"{updated['incident_id']}:{agent_name}"
            ex = db.query(AgentExecution).filter(AgentExecution.idempotency_key == idemp).first()
            if ex:
                ex.checkpoint_id = cp.id
                db.flush()

            # Check deliberate interruption trigger (Scenario C recovery demo)
            if updated.get("interrupt_after") == agent_name and not updated.get("awaiting_approval"):
                updated["interrupted"] = True
                updated["workflow_status"] = "Interrupted"
                inc = db.query(Incident).filter(Incident.id == updated["incident_id"]).first()
                if inc:
                    inc.workflow_status = "Interrupted"
                    inc.status = "Interrupted"
                    db.flush()
                db.add(IncidentEvent(
                    incident_id=updated["incident_id"],
                    event_type="workflow_interrupted",
                    actor="orchestrator",
                    summary=f"Workflow deliberately interrupted after '{agent_name}'. Checkpoint #{cp.sequence_num} persisted (SHA-256: {cp.content_hash[:12]}...).",
                    payload={"checkpoint_id": cp.id, "completed_agents": updated.get("completed_agents", [])},
                ))
                db.flush()

            db.commit()
            return updated

        return RunnableLambda(_wrapped, name=agent_name)

    graph = StateGraph(IncidentWorkflowState)
    for name in AGENT_NAMES:
        graph.add_node(name, make_node(name))

    graph.add_edge(START, AGENT_NAMES[0])
    for prev_name, next_name in zip(AGENT_NAMES, AGENT_NAMES[1:]):
        graph.add_conditional_edges(
            prev_name,
            _make_router(next_name),
            {next_name: next_name, END: END},
        )
    graph.add_edge(AGENT_NAMES[-1], END)
    return graph.compile()


def get_graph_topology() -> dict[str, Any]:
    """Expose compiled LangGraph topology, conditional edges, and LangChain tool catalog."""
    edges = [{"from": "__start__", "to": AGENT_NAMES[0], "type": "direct"}]
    for prev_name, next_name in zip(AGENT_NAMES, AGENT_NAMES[1:]):
        edges.append({
            "from": prev_name,
            "to": next_name,
            "type": "conditional",
            "halt_to": "__end__",
            "condition": "if interrupted or awaiting_approval -> END else next",
        })
    edges.append({"from": AGENT_NAMES[-1], "to": "__end__", "type": "direct"})
    return {
        "stack": get_stack_info(),
        "node_type": "langchain_core.runnables.RunnableLambda",
        "nodes": list(AGENT_NAMES),
        "edges": edges,
        "tools": get_tool_catalog(),
    }


def _build_runnable_config(incident: Incident, run_mode: str) -> RunnableConfig:
    return {
        "run_name": f"opsnexa_{run_mode}_{incident.incident_key}",
        "tags": ["opsnexa-era", "langgraph", "langchain", run_mode],
        "metadata": {
            "incident_id": incident.id,
            "incident_key": incident.incident_key,
            "environment": incident.environment,
            "run_mode": run_mode,
        },
    }


def _initial_state(incident: Incident, interrupt_after: Optional[str] = None) -> IncidentWorkflowState:
    return {
        "incident_id": incident.id,
        "incident_key": incident.incident_key,
        "title": incident.title,
        "description": incident.description,
        "raw_logs": incident.raw_logs or "",
        "source": incident.source,
        "environment": incident.environment,
        "reported_app_hint": incident.application.name if incident.application else None,
        "reported_component_hint": incident.component.name if incident.component else None,
        "completed_agents": [],
        "interrupt_after": interrupt_after,
        "interrupted": False,
        "awaiting_approval": False,
        "approval_override": False,
        "workflow_status": "Running",
        "blackboard_head_ids": [],
        "errors": [],
        "triage_started_at_ts": time.monotonic(),
    }


def run_incident_workflow(
    db: Session,
    incident: Incident,
    interrupt_after: Optional[str] = None,
) -> dict[str, Any]:
    """Execute the 9-agent LangGraph workflow from scratch for an incident."""
    state = _initial_state(incident, interrupt_after=interrupt_after)
    compiled = build_incident_graph(db)
    final_state = compiled.invoke(state, config=_build_runnable_config(incident, "run"))
    return {
        "incident_id": incident.id,
        "incident_key": incident.incident_key,
        "workflow_status": final_state.get("workflow_status"),
        "interrupted": bool(final_state.get("interrupted")),
        "awaiting_approval": bool(final_state.get("awaiting_approval")),
        "completed_agents": final_state.get("completed_agents", []),
        "ticket_key": final_state.get("ticket_key"),
        "priority": final_state.get("priority"),
        "resolver_group": final_state.get("resolver_group"),
        "ownership_uncertain": bool(final_state.get("ownership_uncertain")),
        "is_duplicate": bool(final_state.get("is_duplicate")),
        "cluster_key": final_state.get("cluster_key"),
    }


def resume_incident_workflow(
    db: Session,
    incident: Incident,
    approval_override: bool = False,
    interrupt_after: Optional[str] = None,
) -> dict[str, Any]:
    """Restore latest persisted checkpoint and resume ONLY incomplete agents."""
    cp = irys_adapter.load_latest_checkpoint(db, incident.id)
    if not cp:
        return run_incident_workflow(db, incident, interrupt_after=interrupt_after)

    irys_adapter.mark_checkpoint_restored(db, cp)
    restored_state: IncidentWorkflowState = dict(cp.state_snapshot)  # type: ignore[assignment]
    restored_state["incident_id"] = incident.id
    restored_state["incident_key"] = incident.incident_key
    restored_state["raw_logs"] = incident.raw_logs or ""
    restored_state["completed_agents"] = list(cp.completed_agents or [])
    restored_state["interrupted"] = False
    restored_state["interrupt_after"] = interrupt_after
    restored_state["awaiting_approval"] = False
    restored_state["approval_override"] = approval_override
    restored_state["workflow_status"] = "Running"
    restored_state["triage_started_at_ts"] = time.monotonic()

    incident.workflow_status = "Running"
    incident.status = "Investigating"
    db.add(IncidentEvent(
        incident_id=incident.id,
        event_type="workflow_resumed",
        actor="orchestrator",
        summary=f"Restored checkpoint #{cp.sequence_num} ({len(cp.completed_agents)} agents preserved). Resuming remaining agents without duplicating completed work.",
        payload={"checkpoint_id": cp.id, "completed_agents": cp.completed_agents, "approval_override": approval_override},
    ))
    db.commit()

    compiled = build_incident_graph(db)
    final_state = compiled.invoke(restored_state, config=_build_runnable_config(incident, "resume"))
    skipped = list(cp.completed_agents or [])
    newly_ran = [a for a in (final_state.get("completed_agents") or []) if a not in skipped]
    return {
        "incident_id": incident.id,
        "incident_key": incident.incident_key,
        "restored_from_checkpoint_seq": cp.sequence_num,
        "restored_from_checkpoint_id": cp.id,
        "skipped_completed_agents": skipped,
        "executed_remaining_agents": newly_ran,
        "workflow_status": final_state.get("workflow_status"),
        "awaiting_approval": bool(final_state.get("awaiting_approval")),
        "ticket_key": final_state.get("ticket_key"),
        "priority": final_state.get("priority"),
        "resolver_group": final_state.get("resolver_group"),
    }
