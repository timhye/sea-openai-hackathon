_HIERARCHY_EDGE_TYPE = "part_of"


def collapse_citations(sources: list[dict]) -> list[dict]:
    seen_urls: dict[str, dict] = {}
    for src in sources:
        url = src["url"]
        if url not in seen_urls:
            seen_urls[url] = dict(src)
    unique = list(seen_urls.values())
    for i, src in enumerate(unique, start=1):
        src["local_id"] = i
    return unique


def _source_id_map(original_sources: list[dict], collapsed_sources: list[dict]) -> dict[int, int]:
    url_to_new_id = {src["url"]: src["local_id"] for src in collapsed_sources}
    result: dict[int, int] = {}
    for src in original_sources:
        old_id = src.get("local_id")
        url = src.get("url")
        if isinstance(old_id, int) and url in url_to_new_id:
            result[old_id] = url_to_new_id[url]
    return result


def _remap_source_ids(source_ids, id_map: dict[int, int]) -> list[int]:
    remapped: list[int] = []
    seen: set[int] = set()
    for source_id in source_ids or []:
        new_id = id_map.get(source_id)
        if new_id is None or new_id in seen:
            continue
        remapped.append(new_id)
        seen.add(new_id)
    return remapped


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
    original_sources = state.get("sources", [])
    sources = collapse_citations(original_sources)
    url_to_id: dict[str, int] = {s["url"]: s["local_id"] for s in sources}
    source_id_map = _source_id_map(original_sources, sources)

    nodes, id_map = dedup_nodes(state.get("nodes", []))
    for node in nodes:
        node["sources"] = [
            {**src, "local_id": url_to_id[src["url"]]}
            for src in node.get("sources", [])
            if src.get("url") in url_to_id
        ]
        if "source_ids" in node:
            node["source_ids"] = _remap_source_ids(node.get("source_ids"), source_id_map)

    kept_ids = {n["id"] for n in nodes}
    remapped_edges = []
    for edge in state.get("edges", []):
        src_id = id_map.get(edge["source"], edge["source"])
        tgt_id = id_map.get(edge["target"], edge["target"])
        if src_id in kept_ids and tgt_id in kept_ids:
            remapped_edge = {**edge, "source": src_id, "target": tgt_id}
            if "source_ids" in remapped_edge:
                remapped_edge["source_ids"] = _remap_source_ids(
                    remapped_edge.get("source_ids"),
                    source_id_map,
                )
            remapped_edges.append(remapped_edge)

    edges = insert_target_edges(nodes, dedup_edges(remapped_edges))
    return {"sources": sources, "nodes": nodes, "edges": edges}
