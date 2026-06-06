import {
  Activity,
  AlertCircle,
  Brain,
  ChevronRight,
  CircleDot,
  Loader2,
  Network,
  Play,
  Search,
  Send,
} from "lucide-react";
import { useMemo, useState } from "react";

import { displayEdgeEndpoints } from "./graphModel.js";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

const FAMILIARITIES = [
  { value: "never_heard", label: "New" },
  { value: "know_name", label: "Know name" },
  { value: "use_it", label: "Use it" },
  { value: "fairly_deep", label: "Deep" },
];

const TYPE_COLORS = {
  requires: "#3b82f6",
  explains: "#14b8a6",
  limits: "#ef4444",
  motivates: "#f59e0b",
  applies_to: "#8b5cf6",
  compares_with: "#64748b",
  part_of: "#94a3b8",
};

const LAYER_COLORS = {
  L0: "#111827",
  L1: "#0f766e",
  L2: "#2563eb",
  L3: "#9333ea",
};

const SAMPLE_GRAPH = {
  nodes: [
    {
      id: "flashattention",
      label: "FlashAttention",
      layer: "L0",
      summary: "The central concept being decomposed: FlashAttention.",
      support_level: "strong",
      source_ids: [],
    },
  ],
  edges: [],
  sources: [],
};

export default function App() {
  const [concept, setConcept] = useState("FlashAttention");
  const [familiarity, setFamiliarity] = useState("know_name");
  const [runId, setRunId] = useState(null);
  const [status, setStatus] = useState("idle");
  const [graph, setGraph] = useState(SAMPLE_GRAPH);
  const [selectedNodeId, setSelectedNodeId] = useState("flashattention");
  const [query, setQuery] = useState("How does the mechanism work?");
  const [queryResult, setQueryResult] = useState(null);
  const [events, setEvents] = useState([]);
  const [error, setError] = useState("");

  const selectedNode = useMemo(
    () => graph.nodes.find((node) => node.id === selectedNodeId) || graph.nodes[0],
    [graph.nodes, selectedNodeId],
  );

  async function buildGraph() {
    setError("");
    setStatus("building");
    setQueryResult(null);
    setEvents([{ label: "Build started", tone: "active" }]);
    try {
      const runResponse = await fetch(`${API_URL}/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ concept, familiarity }),
      });
      if (!runResponse.ok) {
        throw new Error(await errorMessage(runResponse));
      }

      const { run_id: nextRunId } = await runResponse.json();
      setRunId(nextRunId);
      setEvents((items) => [...items, { label: `Run ${shortId(nextRunId)} ready`, tone: "ok" }]);

      const nextStatus = await waitForBuild(nextRunId, (stage) => {
        setEvents((items) => [...items, { label: `Stage: ${stage}`, tone: "active" }]);
      });
      const graphResponse = await fetch(`${API_URL}/graph/${nextRunId}`);
      if (!graphResponse.ok) {
        throw new Error("Backend returned an incomplete graph.");
      }
      const nextGraph = await graphResponse.json();
      setStatus(nextStatus.stage);
      setGraph(nextGraph);
      setSelectedNodeId(nextGraph.nodes[0]?.id || null);
      setEvents((items) => [
        ...items,
        { label: `${nextStatus.node_count} nodes mapped`, tone: "ok" },
        { label: `${nextStatus.edge_count} relationships linked`, tone: "ok" },
      ]);
    } catch (err) {
      setStatus("error");
      setError(err.message || "Build failed.");
      setEvents((items) => [...items, { label: "Build failed", tone: "error" }]);
    }
  }

  async function askQuery(event) {
    event.preventDefault();
    if (!runId || !query.trim()) {
      return;
    }

    setError("");
    setStatus("querying");
    setEvents((items) => [...items, { label: "Query submitted", tone: "active" }]);
    try {
      const response = await fetch(`${API_URL}/query`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ run_id: runId, question: query }),
      });
      if (!response.ok) {
        throw new Error(await errorMessage(response));
      }

      const result = await response.json();
      setQueryResult(result);
      setStatus("complete");
      if (result.new_node_ids?.length) {
        const graphResponse = await fetch(`${API_URL}/graph/${runId}`);
        const nextGraph = await graphResponse.json();
        setGraph(nextGraph);
        setSelectedNodeId(result.new_node_ids[0]);
      }
      setEvents((items) => [
        ...items,
        { label: result.action === "expand" ? "Graph expanded" : "Answer synthesized", tone: "ok" },
      ]);
    } catch (err) {
      setStatus("error");
      setError(err.message || "Query failed.");
      setEvents((items) => [...items, { label: "Query failed", tone: "error" }]);
    }
  }

  const stats = {
    nodes: graph.nodes.length,
    edges: graph.edges.length,
    sources: graph.sources.length,
  };

  return (
    <main className="appShell">
      <aside className="controlPanel">
        <div className="brandRow">
          <div className="brandMark">
            <Brain size={20} />
          </div>
          <div>
            <h1>MA-KDS</h1>
            <p>Source-grounded concept graph</p>
          </div>
        </div>

        <section className="panelBlock">
          <label className="fieldLabel" htmlFor="concept">
            Concept
          </label>
          <input
            id="concept"
            value={concept}
            onChange={(event) => setConcept(event.target.value)}
            className="textInput"
          />

          <div className="fieldLabel">Familiarity</div>
          <div className="segmentGroup" role="radiogroup" aria-label="Familiarity">
            {FAMILIARITIES.map((item) => (
              <button
                key={item.value}
                type="button"
                className={item.value === familiarity ? "segment active" : "segment"}
                onClick={() => setFamiliarity(item.value)}
              >
                {item.label}
              </button>
            ))}
          </div>

          <button type="button" className="primaryButton" onClick={buildGraph}>
            {status === "building" ? <Loader2 className="spin" size={18} /> : <Play size={18} />}
            Build
          </button>
        </section>

        <section className="panelBlock">
          <div className="sectionTitle">
            <Activity size={16} />
            Activity
          </div>
          <div className="eventList">
            {(events.length ? events : [{ label: "No active run", tone: "muted" }]).map((item, index) => (
              <div className={`eventItem ${item.tone}`} key={`${item.label}-${index}`}>
                <CircleDot size={12} />
                <span>{item.label}</span>
              </div>
            ))}
          </div>
        </section>
      </aside>

      <section className="graphWorkspace">
        <header className="workspaceHeader">
          <div>
            <div className="eyebrow">Knowledge graph</div>
            <h2>{concept || "Concept"}</h2>
          </div>
          <div className="statStrip">
            <Stat label="Nodes" value={stats.nodes} />
            <Stat label="Edges" value={stats.edges} />
            <Stat label="Sources" value={stats.sources} />
          </div>
        </header>

        {error ? (
          <div className="errorBanner">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        ) : null}

        <GraphCanvas
          nodes={graph.nodes}
          edges={graph.edges}
          selectedNodeId={selectedNode?.id}
          onSelectNode={setSelectedNodeId}
        />
      </section>

      <aside className="detailPanel">
        <section className="panelBlock detailBlock">
          <div className="sectionTitle">
            <Network size={16} />
            Node
          </div>
          {selectedNode ? (
            <>
              <div className="nodeMeta">
                <span style={{ background: LAYER_COLORS[selectedNode.layer] || "#64748b" }}>
                  {selectedNode.layer}
                </span>
                <span>{selectedNode.support_level || "moderate"}</span>
              </div>
              <h3>{selectedNode.label}</h3>
              <p className="summaryText">{selectedNode.summary}</p>
              <div className="sourceLine">
                {selectedNode.source_ids?.length || 0} linked sources
              </div>
            </>
          ) : (
            <p className="summaryText">No node selected.</p>
          )}
        </section>

        <section className="panelBlock">
          <form onSubmit={askQuery} className="queryForm">
            <label className="fieldLabel" htmlFor="query">
              Follow-up
            </label>
            <textarea
              id="query"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              className="queryInput"
              rows={4}
            />
            <button type="submit" className="secondaryButton" disabled={!runId}>
              <Send size={17} />
              Query
            </button>
          </form>
          {queryResult ? (
            <div className="answerBox">
              <div className="answerAction">
                <Search size={14} />
                {queryResult.action}
              </div>
              <p>{queryResult.synthesis}</p>
              <div className="supportList">
                {queryResult.supporting_nodes?.map((node) => (
                  <button
                    type="button"
                    key={node.id}
                    onClick={() => setSelectedNodeId(node.id)}
                  >
                    <ChevronRight size={14} />
                    {node.label}
                  </button>
                ))}
              </div>
            </div>
          ) : null}
        </section>
      </aside>
    </main>
  );
}

function GraphCanvas({ nodes, edges, selectedNodeId, onSelectNode }) {
  const layout = useMemo(() => computeLayout(nodes), [nodes]);
  const nodeById = useMemo(
    () => new Map(nodes.map((node) => [node.id, node])),
    [nodes],
  );

  return (
    <div className="graphFrame">
      <svg viewBox="0 0 960 640" role="img" aria-label="Knowledge graph">
        <defs>
          <marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
            <path d="M0,0 L8,4 L0,8 Z" fill="#94a3b8" />
          </marker>
        </defs>
        <g className="edgeLayer">
          {edges.map((edge, index) => {
            const displayEdge = displayEdgeEndpoints(edge);
            const source = layout.get(displayEdge.source);
            const target = layout.get(displayEdge.target);
            if (!source || !target) {
              return null;
            }
            return (
              <line
                key={`${edge.source}-${edge.target}-${edge.type}-${index}`}
                x1={source.x}
                y1={source.y}
                x2={target.x}
                y2={target.y}
                stroke={TYPE_COLORS[edge.type] || "#94a3b8"}
                markerEnd="url(#arrow)"
              />
            );
          })}
        </g>
        <g className="nodeLayer">
          {nodes.map((node) => {
            const point = layout.get(node.id);
            if (!point) {
              return null;
            }
            const selected = node.id === selectedNodeId;
            return (
              <g
                key={node.id}
                className={selected ? "graphNode selected" : "graphNode"}
                transform={`translate(${point.x} ${point.y})`}
                role="button"
                tabIndex="0"
                onClick={() => onSelectNode(node.id)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    onSelectNode(node.id);
                  }
                }}
              >
                <title>{node.label}</title>
                <circle
                  r={node.layer === "L0" ? 34 : 26}
                  fill={LAYER_COLORS[node.layer] || "#475569"}
                />
                <text textAnchor="middle" y="4">
                  {shortLabel(node.label)}
                </text>
              </g>
            );
          })}
        </g>
      </svg>
      <div className="legendRow">
        {Object.entries(TYPE_COLORS).slice(0, 6).map(([type, color]) => (
          <span key={type}>
            <i style={{ backgroundColor: color }} />
            {type}
          </span>
        ))}
      </div>
    </div>
  );
}

function Stat({ label, value }) {
  return (
    <div className="stat">
      <strong>{value}</strong>
      <span>{label}</span>
    </div>
  );
}

function computeLayout(nodes) {
  const width = 960;
  const height = 640;
  const center = { x: width / 2, y: height / 2 };
  const byLayer = new Map();
  for (const node of nodes) {
    const layer = node.layer || "L2";
    byLayer.set(layer, [...(byLayer.get(layer) || []), node]);
  }

  const radii = { L0: 0, L1: 150, L2: 265, L3: 345 };
  const layout = new Map();
  for (const [layer, layerNodes] of byLayer.entries()) {
    const radius = radii[layer] ?? 345;
    layerNodes.forEach((node, index) => {
      if (radius === 0) {
        layout.set(node.id, center);
        return;
      }
      const angle = -Math.PI / 2 + (Math.PI * 2 * index) / layerNodes.length;
      layout.set(node.id, {
        x: center.x + Math.cos(angle) * radius,
        y: center.y + Math.sin(angle) * radius,
      });
    });
  }
  return layout;
}

function shortLabel(label) {
  if (label.length <= 16) {
    return label;
  }
  return `${label.slice(0, 14)}..`;
}

function shortId(id) {
  return id.slice(0, 8);
}

async function errorMessage(response) {
  try {
    const payload = await response.json();
    return payload.detail || response.statusText;
  } catch {
    return response.statusText;
  }
}

async function waitForBuild(runId, onStage) {
  let lastStage = "";
  for (let attempt = 0; attempt < 80; attempt += 1) {
    const response = await fetch(`${API_URL}/status/${runId}`);
    if (!response.ok) {
      throw new Error(await errorMessage(response));
    }
    const status = await response.json();
    if (status.stage !== lastStage) {
      lastStage = status.stage;
      onStage(status.stage);
    }
    if (status.stage === "complete") {
      return status;
    }
    await delay(250);
  }
  throw new Error("Graph build timed out.");
}

function delay(ms) {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}
