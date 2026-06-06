from __future__ import annotations

from collections import defaultdict
from uuid import uuid4

from app.task_schemas import (
    ConversationRole,
    ConversationTurn,
    ExecutionArtifact,
    ExecutionPlan,
    PlannerContext,
    TaskResult,
)


class TaskConversationMemory:
    """In-memory conversation store for task-run planner context.

    Durable persistence can replace this adapter without mixing conversation
    turns into execution artifacts.
    """

    def __init__(self) -> None:
        self._turns_by_run_id: dict[str, list[ConversationTurn]] = defaultdict(list)

    def append_turn(
        self,
        run_id: str,
        role: ConversationRole | str,
        content: str,
        turn_id: str | None = None,
    ) -> ConversationTurn:
        turn = ConversationTurn(
            id=turn_id or f"turn_{uuid4().hex}",
            run_id=run_id,
            role=role,
            content=content,
        )
        self._turns_by_run_id[run_id].append(turn)
        return turn

    def turns_for_run(self, run_id: str) -> list[ConversationTurn]:
        return list(self._turns_by_run_id.get(run_id, []))


def build_planner_context(
    *,
    run_id: str,
    current_message: str,
    memory: TaskConversationMemory,
    artifacts: list[ExecutionArtifact],
    plan: ExecutionPlan | None = None,
    result: TaskResult | None = None,
    follow_up_of: str | None = None,
) -> PlannerContext:
    return PlannerContext(
        run_id=run_id,
        current_message=current_message,
        prior_turns=memory.turns_for_run(run_id),
        artifacts=list(artifacts),
        plan=plan,
        result=result,
        follow_up_of=follow_up_of,
    )
