export function displayEdgeEndpoints(edge) {
  if (edge.type === "part_of") {
    return { source: edge.target, target: edge.source };
  }
  return { source: edge.source, target: edge.target };
}

export function edgeIdentity(edge) {
  return `${edge.source}::${edge.target}::${edge.type}`;
}
