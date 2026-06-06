import pytest

from app.artifacts import artifacts_from_tool_output
from app.task_schemas import ArtifactType


def test_tool_output_becomes_step_scoped_tool_log_artifact():
    artifacts = artifacts_from_tool_output(
        step_id="inspect_repo",
        tool_id="repo_analyzer_mock",
        output={"tool_id": "repo_analyzer_mock", "summary": "Analyzed 2 files."},
    )

    assert len(artifacts) == 1
    assert artifacts[0].id == "inspect_repo_tool_log"
    assert artifacts[0].type == ArtifactType.tool_log
    assert artifacts[0].step_id == "inspect_repo"
    assert artifacts[0].data["summary"] == "Analyzed 2 files."


def test_declared_tool_artifact_is_preserved_with_tool_log():
    artifacts = artifacts_from_tool_output(
        step_id="write_report",
        tool_id="report_writer_mock",
        output={
            "tool_id": "report_writer_mock",
            "artifact": {
                "type": "markdown",
                "title": "Task Agent Report",
                "data": "- Ready",
            },
        },
    )

    assert [artifact.type for artifact in artifacts] == [
        ArtifactType.markdown,
        ArtifactType.tool_log,
    ]
    assert {artifact.step_id for artifact in artifacts} == {"write_report"}


def test_declared_tool_artifact_rejects_unknown_type():
    with pytest.raises(ValueError):
        artifacts_from_tool_output(
            step_id="write_report",
            tool_id="report_writer_mock",
            output={
                "tool_id": "report_writer_mock",
                "artifact": {"type": "report", "title": "Report", "data": "body"},
            },
        )
