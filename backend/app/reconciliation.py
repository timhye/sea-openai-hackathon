import json
import logging
from app.agents.base import get_client, strip_json_fences
from app.config import settings

_logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "You are a reconciliation agent. Given a set of sibling knowledge nodes (all children of the same layer), "
    "identify: (1) nodes that represent the same concept and should be merged (merges), "
    "(2) pairs of sibling nodes that should be cross-linked because they are closely related (cross_links). "
    'Return JSON: {"merges":[{"node_a_id":"...","node_b_id":"...","canonical_label":"..."}],'
    '"cross_links":[{"source":"...","target":"...","reason":"..."}]}'
)


async def reconcile_node(state: dict) -> dict:
    client = get_client()
    layer_str = f"L{state['current_layer']}"
    layer_nodes = [n for n in state["nodes"] if n.get("layer") == layer_str]

    if len(layer_nodes) < 2:
        return {}

    node_summary = "\n".join(
        f"- {n['id']}: {n['label']} — {n['summary'][:120]}" for n in layer_nodes
    )

    try:
        resp = await client.chat.completions.create(
            model=settings.cheap_model,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": f"Sibling nodes in {layer_str}:\n{node_summary}"},
            ],
        )
        raw = resp.choices[0].message.content
    except Exception as exc:
        _logger.error("reconcile_node LLM call failed (model=%s): %s", settings.cheap_model, exc)
        return {}

    try:
        data = json.loads(strip_json_fences(raw))
    except (json.JSONDecodeError, AttributeError):
        return {}

    cross_links = []
    for cl in data.get("cross_links", []):
        if not isinstance(cl, dict):
            continue
        src, tgt = cl.get("source"), cl.get("target")
        if not src or not tgt:
            _logger.warning("reconcile_node: skipping malformed cross_link: %s", cl)
            continue
        cross_links.append({
            "source": src,
            "target": tgt,
            "type": "compares_with",
            "label": "compares_with",
            "reason": cl.get("reason", ""),
            "support_level": "moderate",
        })

    node_ids = {n["id"] for n in state["nodes"]}
    removed_ids: set[str] = set()
    surviving_nodes = list(state["nodes"])
    for merge in data.get("merges", []):
        remove_id = merge.get("node_b_id")
        if remove_id and remove_id in node_ids:
            removed_ids.add(remove_id)
            surviving_nodes = [n for n in surviving_nodes if n["id"] != remove_id]

    kept_ids = {n["id"] for n in surviving_nodes}
    filtered_edges = [
        e for e in state["edges"] + cross_links
        if e.get("source") in kept_ids and e.get("target") in kept_ids
    ]

    return {
        "nodes": surviving_nodes,
        "edges": filtered_edges,
    }
