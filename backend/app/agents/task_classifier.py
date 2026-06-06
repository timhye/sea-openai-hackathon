from __future__ import annotations

from typing import Literal


TaskCategory = Literal[
    "repo_analysis",
    "reporting",
    "investigation",
    "maintenance",
]


def classify_task(task: str) -> dict:
    """Infer a lightweight intent from free-form task text."""
    text = task.lower()
    if any(keyword in text for keyword in ("analyze", "analysis", "investigate", "research", "inspect")):
        category = "investigation"
        capabilities = ["repo_read", "analysis"]
    elif any(keyword in text for keyword in ("report", "summarize", "write", "documentation")):
        category = "reporting"
        capabilities = ["repo_read", "analysis", "report_writing"]
    elif any(keyword in text for keyword in ("cleanup", "refactor", "maintenance", "fix", "audit")):
        category = "maintenance"
        capabilities = ["repo_read", "modification", "risk_assessment"]
    else:
        category = "repo_analysis"
        capabilities = ["repo_read", "analysis"]

    if any(keyword in text for keyword in ("delete", "remove", "wipe", "rollback")):
        capabilities.append("destructive_action")

    return {
        "intent": {
            "category": category,
            "summary": task.strip(),
        },
        "required_capabilities": capabilities,
    }
