# Task Agent Product Contract

This document records the pivot decision for the task-agent MVP. It is the
product contract for the new runtime and should be used as the source of truth
for follow-on task-agent tickets.

## Decision Summary

- The old concept-map flow is kept temporarily as a legacy path.
- Existing concept-map routes remain available during the pivot:
  - `POST /run`
  - `POST /query`
  - `GET /graph/{run_id}`
  - `GET /run/{run_id}/stream`
- The new task-agent runtime is built in parallel instead of mutating the
  concept graph runtime.
- The new primary API namespace is `/tasks/*`.
- New backend modules use task-specific names and contracts:
  - `backend/app/task_schemas.py`
  - `backend/app/task_state.py`
  - `backend/app/task_graph.py`
  - `backend/app/tools/`

## MVP Task Definition

A task is a user request that can be planned into ordered execution steps,
optionally routed through tools, and summarized into final artifacts. A task run
must expose enough state for the frontend to show progress, approvals, tool
activity, produced artifacts, and final next actions.

The first MVP should support these demo task shapes:

- Read-only repository analysis.
- Web research plus report writing.
- Multi-tool task planning with dependencies.
- Approval-required action before risky execution.
- Missing capability response when no registered tool can satisfy a request.
- Tool failure handling with a visible failed step.
- Follow-up refinement of an existing task result.

## First MVP Tools

The first pivot MVP should include deterministic mock tools before real
connectors:

- `repo_analyzer_mock`
- `web_search_mock`
- `report_writer_mock`
- `file_reader_mock`
- `message_sender_mock`

Real connectors are intentionally deferred until the planner, state model,
approval path, and deterministic tests are in place.

## Boundaries

Concept-map data models such as graph nodes, graph edges, graph snapshots, and
concept hierarchy edges are not task-agent contracts. They may stay in the repo
while legacy routes exist, but new task tickets should not depend on concept
graph semantics.

The task-agent runtime should own:

- task status and step status;
- tool capability discovery;
- execution plan validation;
- approval requests and risk gates;
- execution artifacts;
- task streaming events;
- durable task-run persistence when that ticket lands.

## Migration Rule

Do not rename or remove concept-map files as part of the first task-agent MVP.
Add the task runtime in parallel, verify it with deterministic fixtures, and
decommission or isolate the old runtime only after the task-agent path can run
end to end.
