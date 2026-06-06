from __future__ import annotations

from collections.abc import Iterable
from copy import deepcopy
from typing import Any

from app.state import Replace


def _to_list(value: object) -> list[dict]:
    if isinstance(value, Replace):
        return list(value.items)
    if not value:
        return []
    if isinstance(value, list):
        return value
    return list(value)  # type: ignore[arg-type]


def _event(type_: str, phase: str, data: dict, *, layer: str | None = None) -> dict:
    return {
        "type": type_,
        "phase": phase,
        "layer": layer,
        "seq": None,
        "data": data,
    }


class TaskEventTranslator:
    def __init__(self):
        self.state: dict[str, Any] = {}
        self.steps: dict[str, dict] = {}
        self.artifacts: dict[str, dict] = {}
        self._error_count = 0
        self._approval_count = 0
        self._complete_emitted = False

    def snapshot(self) -> dict:
        return {
            "run_id": self.state.get("run_id"),
            "task": self.state.get("task"),
            "status": self.state.get("status"),
            "intent": deepcopy(self.state.get("intent")),
            "required_capabilities": list(self.state.get("required_capabilities", [])),
            "selected_tools": list(self.state.get("selected_tools", [])),
            "plan": deepcopy(self.state.get("plan")),
            "steps": list(self.state.get("steps", [])),
            "approvals": list(self.state.get("approvals", [])),
            "artifacts": list(self.state.get("artifacts", [])),
            "result": deepcopy(self.state.get("result")),
            "errors": list(self.state.get("errors", [])),
            "conversation_turns": list(self.state.get("conversation_turns", [])),
        }

    def translate(self, node_name: str, update: dict, *, phase: str = "run") -> list[dict]:
        events: list[dict] = []
        payload = update or {}

        previous_status = self.state.get("status")
        if "status" in payload:
            status = payload["status"]
            if status != previous_status:
                events.append(_event("status_changed", phase, {"status": status}))
                self.state["status"] = status

        if "intent" in payload and payload["intent"] is not None:
            events.append(_event("intent_classified", phase, {"intent": payload["intent"]}))
            self.state["intent"] = payload["intent"]

        if "required_capabilities" in payload:
            caps = list(payload["required_capabilities"] or [])
            prev_caps = list(self.state.get("required_capabilities", []))
            if caps != prev_caps:
                events.append(
                    _event("capabilities_inferred", phase, {"required_capabilities": caps})
                )
                self.state["required_capabilities"] = caps

        if "selected_tools" in payload:
            tools = list(payload["selected_tools"] or [])
            prev_tools = list(self.state.get("selected_tools", []))
            if tools != prev_tools:
                events.append(_event("tool_selected", phase, {"selected_tools": tools}))
                self.state["selected_tools"] = tools

        if "plan" in payload:
            plan = payload["plan"]
            if plan != self.state.get("plan"):
                events.append(_event("plan_created", phase, {"plan": plan}))
                self.state["plan"] = plan

        if "steps" in payload:
            events.extend(self._translate_steps(payload["steps"], phase=phase))
            self.state["steps"] = list(_to_list(payload["steps"]))

        if "approvals" in payload:
            approvals = list(_to_list(payload["approvals"]))
            if approvals:
                events.extend(self._translate_approvals(approvals, phase=phase))
                self.state["approvals"] = approvals
            else:
                self.state["approvals"] = approvals

        if "artifacts" in payload:
            events.extend(self._translate_artifacts(payload["artifacts"], phase=phase))
            self.state["artifacts"] = list(_to_list(payload["artifacts"]))

        if "result" in payload and payload["result"] is not None:
            events.append(_event("result_ready", phase, {"result": payload["result"]}))
            self.state["result"] = payload["result"]

        if "errors" in payload:
            errors = list(_to_list(payload["errors"]))
            events.extend(self._translate_errors(errors, phase=phase))
            self.state["errors"] = errors

        if "run_id" in payload:
            self.state["run_id"] = payload["run_id"]
        if "task" in payload:
            self.state["task"] = payload["task"]
        if "user_context" in payload:
            self.state["user_context"] = payload["user_context"]
        if "conversation_turns" in payload:
            self.state["conversation_turns"] = list(_to_list(payload["conversation_turns"]))

        current_status = self.state.get("status")
        if current_status in {"completed", "cancelled", "error"} and not self._complete_emitted:
            events.append(_event("complete", phase, {"status": current_status}))
            self._complete_emitted = True
        if (
            not self._complete_emitted
            and isinstance(payload.get("result"), dict)
            and payload["result"].get("status") in {"ok", "cancelled", "error"}
        ):
            events.append(_event("complete", phase, {"status": payload["result"].get("status")}))
            self._complete_emitted = True

        return events

    def approval_requested_event(self, payload: dict | None, *, phase: str = "run") -> dict:
        payload = payload or {}
        return _event("approval_requested", phase, {
            "status": payload.get("status"),
            "selected_tools": payload.get("selected_tools"),
            "reason": payload.get("reason"),
        })

    def _translate_steps(self, raw_steps: object, *, phase: str) -> list[dict]:
        next_steps = [step for step in _to_list(raw_steps) if isinstance(step, dict)]
        events: list[dict] = []

        for step in next_steps:
            step_id = step.get("id")
            if not step_id:
                continue
            prior = self.steps.get(step_id)
            if prior is None:
                events.append(_event("step_started", phase, {"id": step_id, **step}))
            elif prior.get("status") != step.get("status"):
                if step.get("status") == "completed":
                    events.append(_event("step_completed", phase, {"id": step_id, **step}))
                elif step.get("status") == "failed":
                    events.append(_event("step_failed", phase, {"id": step_id, **step}))
                else:
                    events.append(_event("step_progress", phase, {"id": step_id, **step}))
            elif prior.get("progress") != step.get("progress"):
                events.append(_event("step_progress", phase, {"id": step_id, **step}))
            self.steps[step_id] = dict(step)

        return events

    def _translate_artifacts(self, raw_artifacts: object, *, phase: str) -> list[dict]:
        next_artifacts = [artifact for artifact in _to_list(raw_artifacts) if isinstance(artifact, dict)]
        events: list[dict] = []

        for artifact in next_artifacts:
            artifact_id = artifact.get("id")
            if not artifact_id:
                continue
            if artifact_id not in self.artifacts:
                events.append(_event("artifact_created", phase, artifact))
            elif self.artifacts[artifact_id] != artifact:
                events.append(_event("artifact_created", phase, artifact))
            self.artifacts[artifact_id] = artifact

        return events

    def _translate_approvals(self, approvals: list[dict], *, phase: str) -> list[dict]:
        events: list[dict] = []
        if len(approvals) > self._approval_count:
            latest = approvals[-1]
            if isinstance(latest, dict):
                status = "approved" if latest.get("approved") else "rejected"
                if latest.get("approved") is None:
                    status = "unknown"
                events.append(_event("approval_resolved", phase, {
                    "status": status,
                    "approval": latest,
                }))
            self._approval_count = len(approvals)
        return events

    def _translate_errors(self, errors: list[dict], *, phase: str) -> list[dict]:
        events: list[dict] = []
        if len(errors) > self._error_count:
            for error in errors[self._error_count :]:
                if isinstance(error, dict):
                    events.append(_event("error", phase, error))
            self._error_count = len(errors)
        return events
