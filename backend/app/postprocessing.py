_HIERARCHY_EDGE_TYPE = "part_of"


def collapse_citations(sources: list[dict]) -> list[dict]:
    seen_urls: dict[str, dict] = {}
    for src in sources:
        url = src["url"]
        if url not in seen_urls:
            seen_urls[url] = src
    unique = list(seen_urls.values())
    for i, src in enumerate(unique, start=1):
        src["local_id"] = i
    return unique


def dedup_nodes(nodes: list[dict]) -> tuple[list[dict], dict[str, str]]:
    seen_labels: dict[str, str] = {}  # label -> kept id
    result = []
    id_map: dict[str, str] = {}  # removed id -> kept id
    for node in nodes:
        label = node["label"]
        if label not in seen_labels:
            seen_labels[label] = node["id"]
            result.append(node)
        else:
            id_map[node["id"]] = seen_labels[label]
    return result, id_map


def dedup_edges(edges: list[dict]) -> list[dict]:
    seen: set[tuple[str | None, str | None, str | None]] = set()
    result = []
    for edge in edges:
        key = (edge.get("source"), edge.get("target"), edge.get("type"))
        if key in seen:
            continue
        seen.add(key)
        result.append(edge)
    return result


def insert_target_edges(nodes: list[dict], edges: list[dict]) -> list[dict]:
    l0 = next((n for n in nodes if n.get("layer") == "L0"), None)
    if l0 is None:
        return edges
    l1_nodes = [n for n in nodes if n.get("layer") == "L1"]
    existing_keys = {(e.get("source"), e.get("target"), e.get("type")) for e in edges}
    new_edges = list(edges)
    for l1 in l1_nodes:
        key = (l1["id"], l0["id"], _HIERARCHY_EDGE_TYPE)
        if key not in existing_keys:
            new_edges.append({
                "source": l1["id"],
                "target": l0["id"],
                "type": _HIERARCHY_EDGE_TYPE,
                "label": _HIERARCHY_EDGE_TYPE,
                "reason": f"{l1['label']} is part of {l0['label']}",
                "support_level": "strong",
            })
            existing_keys.add(key)
    return new_edges


def postprocess_node(state: dict) -> dict:
    sources = collapse_citations(state.get("sources", []))
    url_to_id: dict[str, int] = {s["url"]: s["local_id"] for s in sources}

    nodes, id_map = dedup_nodes(state.get("nodes", []))
    for node in nodes:
        node["sources"] = [
            {**src, "local_id": url_to_id[src["url"]]}
            for src in node.get("sources", [])
            if src.get("url") in url_to_id
        ]

    kept_ids = {n["id"] for n in nodes}
    remapped_edges = []
    for edge in state.get("edges", []):
        src_id = id_map.get(edge["source"], edge["source"])
        tgt_id = id_map.get(edge["target"], edge["target"])
        if src_id in kept_ids and tgt_id in kept_ids:
            remapped_edges.append({**edge, "source": src_id, "target": tgt_id})

    edges = insert_target_edges(nodes, dedup_edges(remapped_edges))
    return {"sources": sources, "nodes": nodes, "edges": edges}
