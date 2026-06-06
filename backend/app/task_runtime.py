from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from app.agents.base import traced_task_run, update_current_trace_metadata
from app.agents.execution_planner import ExecutionPlanner, PlannerOutput
from app.task_schemas import (
    ApprovalRequest,
    ExecutionArtifact,
    ExecutionPlan,
    StepStatus,
    TaskDebugInfo,
    TaskPromptSource,
    TaskResult,
    TaskRunSnapshot,
    TaskStatus,
    TaskTraceMetadata,
    ToolSelection,
)
from app.task_snapshot_graph import compiled_task_snapshot_graph
from app.tools.dispatcher import ToolDispatcher
from app.tools.mock_tools import register_mock_tools
from app.tools.registry import ToolRegistry


def task_config(run_id: str) -> dict:
    return {"configurable": {"thread_id": f"task:{run_id}"}}


@dataclass
class TaskRunRecord:
    run_id: str
    task: str
    planner_output: PlannerOutput
    status: TaskStatus = TaskStatus.received
    plan: ExecutionPlan | None = None
    approvals: list[ApprovalRequest] = field(default_factory=list)
    artifacts: list[ExecutionArtifact] = field(default_factory=list)
    result: TaskResult | None = None
    errors: list[dict[str, Any]] = field(default_factory=list)
    approved_step_ids: set[str] = field(default_factory=set)
    rejected_step_ids: set[str] = field(default_factory=set)
    events: list[dict[str, Any]] = field(default_factory=list)
    seq: int = 0

    def snapshot(self) -> TaskRunSnapshot:
        return TaskRunSnapshot(
            run_id=self.run_id,
            task=self.task,
            status=self.status,
            intent=self.planner_output.intent,
            selected_tools=self.planner_output.selected_tools,
            plan=self.plan,
            approvals=self.approvals,
            artifacts=self.artifacts,
            result=self.result,
            missing_capabilities=self.planner_output.missing_capabilities,
            errors=self.errors,
            debug=self.debug_info(),
        )

    def trace_name(self) -> str:
        return "task_run"

    def trace_metadata(self) -> TaskTraceMetadata:
        return TaskTraceMetadata(
            run_id=self.run_id,
            selected_tool_ids=[
                selection.tool_id for selection in self.planner_output.selected_tools
            ],
            approval_count=len(self.approvals),
            artifact_count=len(self.artifacts),
            final_status=self.status,
        )

    def debug_info(self) -> TaskDebugInfo:
        return TaskDebugInfo(
            trace_name=self.trace_name(),
            prompt_source=TaskPromptSource(
                type="inline",
                label="ExecutionPlanner deterministic planner",
            ),
            planner_rationale=self.plan.rationale if self.plan else "",
            selected_tools=self.planner_output.selected_tools,
            step_logs=[
                {
                    "step_id": step.id,
                    "span_name": "execute_step",
                    "message": f"{step.title}: {step.status.value}.",
                    "status": step.status,
                    "metadata": {
                        "tool_id": step.tool_id,
                        "requires_approval": step.requires_approval,
                    },
                }
                for step in (self.plan.steps if self.plan else [])
            ],
            errors=[
                {
                    "step_id": error.get("step_id"),
                    "message": "Step failed. See task errors for user-facing details.",
                }
                for error in self.errors
            ],
            metadata=self.trace_metadata(),
        )

    @classmethod
    def from_snapshot(cls, values: dict[str, Any]) -> "TaskRunRecord":
        snapshot = TaskRunSnapshot.model_validate(values)
        planner_output = PlannerOutput(
            intent=snapshot.intent,
            selected_tools=snapshot.selected_tools,
            plan=snapshot.plan or ExecutionPlan(steps=[], rationale="Recovered task run."),
            missing_capabilities=snapshot.missing_capabilities,
        )
        approved_step_ids = {
            approval.step_id
            for approval in snapshot.approvals
            if approval.status == "approved"
        }
        rejected_step_ids = {
            approval.step_id
            for approval in snapshot.approvals
            if approval.status == "rejected"
        }
        return cls(
            run_id=snapshot.run_id,
            task=snapshot.task,
            planner_output=planner_output,
            status=snapshot.status,
            plan=snapshot.plan,
            approvals=snapshot.approvals,
            artifacts=snapshot.artifacts,
            result=snapshot.result,
            errors=snapshot.errors,
            approved_step_ids=approved_step_ids,
            rejected_step_ids=rejected_step_ids,
        )


class TaskEventHub:
    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue]] = {}

    def subscribe(self, run_id: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        self._subscribers.setdefault(run_id, set()).add(queue)
        return queue

    def unsubscribe(self, run_id: str, queue: asyncio.Queue) -> None:
        subscribers = self._subscribers.get(run_id)
        if not subscribers:
            return
        subscribers.discard(queue)
        if not subscribers:
            self._subscribers.pop(run_id, None)

    def publish(self, run_id: str, event: dict[str, Any]) -> None:
        for queue in self._subscribers.get(run_id, set()):
            queue.put_nowait(event)


class TaskRunStore:
    def __init__(
        self,
        registry: ToolRegistry | None = None,
        dispatcher: ToolDispatcher | None = None,
        graph=compiled_task_snapshot_graph,
    ) -> None:
        self.registry = registry or register_mock_tools(ToolRegistry())
        self.planner = ExecutionPlanner(self.registry)
        self.dispatcher = dispatcher or ToolDispatcher(self.registry)
        self.graph = graph
        self.hub = TaskEventHub()
        self._runs: dict[str, TaskRunRecord] = {}

    async def create_task(
        self,
        task: str,
        selected_tools: list[ToolSelection] | None = None,
    ) -> TaskRunRecord:
        run_id = str(uuid4())

        async def _create():
            planner_output = self.planner.plan(task, selected_tools)
            record = TaskRunRecord(
                run_id=run_id,
                task=task,
                planner_output=planner_output,
                status=TaskStatus.planning,
                plan=planner_output.plan,
            )
            self._runs[run_id] = record

            if planner_output.missing_capabilities:
                record.status = TaskStatus.failed
                record.errors = [
                    {
                        "message": "Missing required capability.",
                        "capabilities": planner_output.missing_capabilities,
                    }
                ]
                self._emit(record, "debug_updated", record.debug_info().model_dump(mode="json"))
                self._emit(record, "task_failed", {
                    "status": record.status.value,
                    "errors": record.errors,
                })
                await self._persist(record)
                update_current_trace_metadata(
                    name=record.trace_name(),
                    thread_id=record.run_id,
                    metadata=record.trace_metadata().model_dump(mode="json"),
                )
                return record

            await self._dispatch(record)
            await self._persist(record)
            update_current_trace_metadata(
                name=record.trace_name(),
                thread_id=record.run_id,
                metadata=record.trace_metadata().model_dump(mode="json"),
            )
            return record

        return await traced_task_run(
            _create,
            trace_name="task_run",
            run_id=run_id,
            metadata={
                "run_id": run_id,
                "selected_tool_ids": [],
                "approval_count": 0,
                "artifact_count": 0,
                "final_status": TaskStatus.received.value,
            },
        )

    def get(self, run_id: str) -> TaskRunRecord | None:
        record = self._runs.get(run_id)
        if record is not None:
            return record

        snapshot = self.graph.get_state(task_config(run_id))
        if not snapshot.values:
            return None

        recovered = TaskRunRecord.from_snapshot(snapshot.values)
        self._runs[run_id] = recovered
        return recovered

    async def resolve_approval(
        self,
        run_id: str,
        approval_id: str,
        decision: str,
    ) -> TaskRunRecord:
        async def _message():
            record = self.get(run_id)
            if record is None:
                raise KeyError(run_id)
            approval = next(
                (approval for approval in record.approvals if approval.id == approval_id),
                None,
            )
            if approval is None:
                raise KeyError(approval_id)
            if decision not in {"approved", "rejected"}:
                raise ValueError("decision must be approved or rejected")

            approval.status = decision
            self._emit(record, "approval_resolved", approval.model_dump(mode="json"))

            if decision == "rejected":
                record.rejected_step_ids.add(approval.step_id)
                record.plan = mark_step_status(record.plan, approval.step_id, StepStatus.skipped)
                record.status = TaskStatus.failed
                record.errors = [
                    *record.errors,
                    {"step_id": approval.step_id, "message": "Approval rejected."},
                ]
                self._emit(record, "debug_updated", record.debug_info().model_dump(mode="json"))
                self._emit(record, "task_failed", {
                    "status": record.status.value,
                    "errors": record.errors,
                })
                await self._persist(record)
                update_current_trace_metadata(
                    name="task_message",
                    thread_id=record.run_id,
                    metadata=record.trace_metadata().model_dump(mode="json"),
                )
                return record

            record.approved_step_ids.add(approval.step_id)
            await self._dispatch(record)
            await self._persist(record)
            update_current_trace_metadata(
                name="task_message",
                thread_id=record.run_id,
                metadata=record.trace_metadata().model_dump(mode="json"),
            )
            return record

        return await traced_task_run(
            _message,
            trace_name="task_message",
            run_id=run_id,
            metadata={"run_id": run_id},
        )

    async def stream(self, run_id: str):
        record = self.get(run_id)
        if record is None:
            raise KeyError(run_id)
        queue = self.hub.subscribe(run_id)
        try:
            yield {
                "type": "snapshot",
                "seq": 0,
                "run_id": run_id,
                "data": record.snapshot().model_dump(mode="json"),
            }
            for event in record.events:
                yield event
            while True:
                yield await queue.get()
        finally:
            self.hub.unsubscribe(run_id, queue)

    async def _dispatch(self, record: TaskRunRecord) -> None:
        if record.plan is None:
            return
        record.status = TaskStatus.executing
        self._emit(record, "task_status", {"status": record.status.value})
        result = await self.dispatcher.dispatch(
            record.plan,
            context={
                "task": record.task,
                "file_contents": {
                    "README.md": "Task agent smoke README.",
                    "backend/config/config.yaml": "main_model: gpt-4o-mini",
                },
            },
            approved_step_ids=record.approved_step_ids,
        )
        record.status = result.status
        record.plan = ExecutionPlan(steps=result.steps, rationale=record.plan.rationale)
        record.approvals = merge_approvals(record.approvals, result.approvals)
        record.artifacts = merge_artifacts(record.artifacts, result.artifacts)
        record.result = result.result
        record.errors = result.errors

        for step in result.steps:
            if step.status == StepStatus.failed:
                self._emit(record, "step_failed", {
                    "step_id": step.id,
                    "message": next(
                        (
                            error["message"]
                            for error in result.errors
                            if error.get("step_id") == step.id
                        ),
                        "Step failed.",
                    ),
                })
            else:
                self._emit(record, "step_updated", {
                    "step_id": step.id,
                    "status": step.status.value,
                })

        for approval in result.approvals:
            self._emit(record, "approval_required", approval.model_dump(mode="json"))

        for artifact in result.artifacts:
            self._emit(record, "artifact_created", artifact.model_dump(mode="json"))

        self._emit(record, "debug_updated", record.debug_info().model_dump(mode="json"))

        if record.status == TaskStatus.awaiting_approval:
            self._emit(record, "task_status", {"status": record.status.value})
        elif record.status == TaskStatus.failed:
            self._emit(record, "task_failed", {
                "status": record.status.value,
                "errors": record.errors,
            })
        else:
            self._emit(record, "task_completed", {
                "status": record.status.value,
                "result": record.result.model_dump(mode="json") if record.result else None,
            })

    async def _persist(self, record: TaskRunRecord) -> None:
        await asyncio.to_thread(
            self.graph.invoke,
            record.snapshot().model_dump(mode="json"),
            task_config(record.run_id),
        )

    def _emit(self, record: TaskRunRecord, event_type: str, data: dict[str, Any]) -> None:
        record.seq += 1
        event = {
            "type": event_type,
            "seq": record.seq,
            "run_id": record.run_id,
            "data": data,
        }
        record.events.append(event)
        self.hub.publish(record.run_id, event)


def merge_approvals(
    existing: list[ApprovalRequest],
    incoming: list[ApprovalRequest],
) -> list[ApprovalRequest]:
    by_id = {approval.id: approval for approval in existing}
    for approval in incoming:
        if approval.id not in by_id:
            by_id[approval.id] = approval
    return list(by_id.values())


def merge_artifacts(
    existing: list[ExecutionArtifact],
    incoming: list[ExecutionArtifact],
) -> list[ExecutionArtifact]:
    by_id = {artifact.id: artifact for artifact in existing}
    for artifact in incoming:
        by_id[artifact.id] = artifact
    return list(by_id.values())


def mark_step_status(
    plan: ExecutionPlan | None,
    step_id: str,
    status: StepStatus,
) -> ExecutionPlan | None:
    if plan is None:
        return None
    return ExecutionPlan(
        rationale=plan.rationale,
        steps=[
            step.model_copy(update={"status": status}) if step.id == step_id else step
            for step in plan.steps
        ],
    )
