from app.task_memory import TaskConversationMemory, build_planner_context
from app.task_schemas import ExecutionArtifact, ExecutionPlan, ExecutionStep, TaskResult


def test_completed_run_follow_up_context_includes_prior_turns_and_artifacts():
    run_id = "run_multi_tool"
    step = ExecutionStep(
        id="write_report",
        title="Write report",
        description="Write the report artifact.",
        status="completed",
    )
    artifact = ExecutionArtifact(
        id="artifact_report",
        type="markdown",
        title="Task Agent Report",
        data="- Finding",
        step_id=step.id,
    )
    plan = ExecutionPlan(steps=[step], rationale="Write the report before refining it.")
    result = TaskResult(
        summary="Repository report is ready.",
        artifacts=[artifact],
        next_actions=["Review the report."],
    )
    memory = TaskConversationMemory()
    memory.append_turn(run_id, "user", "Inspect the repo and write a report.", "turn_1")
    memory.append_turn(run_id, "assistant", "Repository report is ready.", "turn_2")

    follow_up = "Revise that report to emphasize approval risks."
    memory.append_turn(run_id, "user", follow_up, turn_id="turn_3")
    context = build_planner_context(
        run_id=run_id,
        current_message=follow_up,
        memory=memory,
        artifacts=[artifact],
        plan=plan,
        result=result,
    )

    assert context.current_message == follow_up
    assert [turn.content for turn in context.prior_turns] == [
        "Inspect the repo and write a report.",
        "Repository report is ready.",
        follow_up,
    ]
    assert context.artifacts == [artifact]
    assert all(turn.id != artifact.id for turn in context.prior_turns for artifact in context.artifacts)


def test_task_conversation_memory_is_scoped_by_run_id():
    memory = TaskConversationMemory()
    memory.append_turn("run_a", "user", "First run")
    memory.append_turn("run_b", "user", "Second run")

    assert [turn.content for turn in memory.turns_for_run("run_a")] == ["First run"]
    assert [turn.content for turn in memory.turns_for_run("run_b")] == ["Second run"]
