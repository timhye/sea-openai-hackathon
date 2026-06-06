import { ConceptGraph } from "@/types/conceptGraph";

export const flashAttentionGraph: ConceptGraph = {
  id: "flashattention-root",
  title: "FlashAttention Concept Map",
  topic: "FlashAttention",
  description:
    "Explore the core ideas, mechanisms, and limitations behind memory-efficient attention.",
  layoutMode: "concept-map",
  rootId: "flashattention",
  nodes: [
    {
      id: "flashattention",
      label: "FlashAttention",
      kind: "root",
      category: "Root concept",
      summary:
        "An IO-aware attention algorithm that reduces memory movement and speeds up Transformer attention.",
      support: "STRONG",
      sources: [{ title: "FlashAttention paper", type: "paper" }],
    },
    {
      id: "attention-mechanism",
      label: "Attention mechanism",
      kind: "child",
      category: "Core idea",
      summary:
        "The base Transformer operation that compares queries and keys to weight values.",
      relationToParent:
        "FlashAttention computes the same attention result while changing how intermediate data is handled.",
      support: "STRONG",
      sources: [{ title: "Transformer attention reference", type: "placeholder" }],
    },
    {
      id: "gpu-memory",
      label: "GPU memory hierarchy",
      kind: "child",
      category: "Prerequisite",
      summary:
        "The difference between fast on-chip SRAM and slower high-bandwidth memory.",
      relationToParent:
        "FlashAttention is motivated by the cost of moving data between different GPU memory levels.",
      support: "STRONG",
      sources: [{ title: "GPU memory hierarchy overview", type: "placeholder" }],
    },
    {
      id: "sram-tiling",
      label: "SRAM tiling",
      kind: "child",
      category: "Mechanism",
      summary:
        "Splits attention computation into blocks that fit into fast on-chip memory.",
      relationToParent:
        "Tiling lets FlashAttention avoid materializing the full attention matrix in slow memory.",
      support: "STRONG",
      sources: [{ title: "Tiling technique explanation", type: "placeholder" }],
    },
    {
      id: "online-softmax",
      label: "Online softmax",
      kind: "child",
      category: "Mechanism",
      summary:
        "Computes softmax incrementally while preserving numerical stability.",
      relationToParent:
        "FlashAttention uses online softmax to combine block results without storing the full score matrix.",
      support: "STRONG",
      sources: [{ title: "Online normalizer trick", type: "placeholder" }],
    },
    {
      id: "hbm-bottleneck",
      label: "HBM bottleneck",
      kind: "child",
      category: "Motivation",
      summary:
        "A performance limit caused by expensive reads and writes to high-bandwidth memory.",
      relationToParent:
        "FlashAttention improves speed mainly by reducing unnecessary HBM traffic.",
      support: "MEDIUM",
      sources: [{ title: "Memory bandwidth bottleneck note", type: "placeholder" }],
    },
    {
      id: "fused-kernel",
      label: "Fused kernel execution",
      kind: "child",
      category: "Implementation",
      summary:
        "Combines multiple attention steps into fewer GPU kernels to reduce overhead.",
      relationToParent:
        "FlashAttention fuses operations that are often separate in standard attention implementations.",
      support: "MEDIUM",
      sources: [{ title: "CUDA kernel fusion placeholder", type: "placeholder" }],
    },
  ],
  edges: [
    {
      id: "e1",
      source: "flashattention",
      target: "attention-mechanism",
      relation: "requires",
      label: "requires",
    },
    {
      id: "e2",
      source: "flashattention",
      target: "gpu-memory",
      relation: "requires",
      label: "requires",
    },
    {
      id: "e3",
      source: "flashattention",
      target: "sram-tiling",
      relation: "explains",
      label: "uses",
    },
    {
      id: "e4",
      source: "flashattention",
      target: "online-softmax",
      relation: "explains",
      label: "uses",
    },
    {
      id: "e5",
      source: "flashattention",
      target: "hbm-bottleneck",
      relation: "motivates",
      label: "motivated by",
    },
    {
      id: "e6",
      source: "flashattention",
      target: "fused-kernel",
      relation: "enables",
      label: "implemented as",
    },
  ],
};

export const onlineSoftmaxGraph: ConceptGraph = {
  id: "online-softmax-deep-dive",
  title: "Online Softmax Deep Dive",
  topic: "Online softmax",
  description:
    "Understand how online softmax makes blockwise attention possible without losing numerical stability.",
  layoutMode: "deep-dive-tree",
  rootId: "online-softmax",
  nodes: [
    {
      id: "online-softmax",
      label: "Online softmax",
      kind: "root",
      category: "Root concept",
      summary:
        "A way to compute softmax incrementally across blocks while tracking normalization statistics.",
      support: "STRONG",
      sources: [{ title: "Online softmax derivation placeholder", type: "placeholder" }],
    },
    {
      id: "running-max",
      label: "Running maximum",
      kind: "child",
      category: "Numerical stability",
      summary:
        "Tracks the maximum logit seen so far to avoid overflow during exponentiation.",
      relationToParent:
        "The running maximum allows each block to be rescaled consistently.",
      support: "STRONG",
      sources: [{ title: "Stable softmax note", type: "placeholder" }],
    },
    {
      id: "running-sum",
      label: "Running denominator",
      kind: "child",
      category: "Normalization",
      summary: "Maintains the softmax denominator as new blocks are processed.",
      relationToParent:
        "The denominator must be updated when the running maximum changes.",
      support: "STRONG",
      sources: [{ title: "Normalizer recurrence placeholder", type: "placeholder" }],
    },
    {
      id: "blockwise-update",
      label: "Blockwise update rule",
      kind: "child",
      category: "Mechanism",
      summary:
        "Combines each new block with previous statistics using rescaling factors.",
      relationToParent:
        "This is the core trick that lets FlashAttention avoid storing the full attention matrix.",
      support: "STRONG",
      sources: [{ title: "Blockwise update proof placeholder", type: "placeholder" }],
    },
    {
      id: "numerical-stability",
      label: "Numerical stability",
      kind: "child",
      category: "Why it matters",
      summary:
        "Prevents exponentials from becoming too large or too small during softmax.",
      relationToParent:
        "Online softmax must match normal softmax while staying stable on GPU hardware.",
      support: "MEDIUM",
      sources: [{ title: "Floating point stability placeholder", type: "placeholder" }],
    },
  ],
  edges: [
    {
      id: "os1",
      source: "online-softmax",
      target: "running-max",
      relation: "explains",
      label: "tracks",
    },
    {
      id: "os2",
      source: "online-softmax",
      target: "running-sum",
      relation: "explains",
      label: "tracks",
    },
    {
      id: "os3",
      source: "online-softmax",
      target: "blockwise-update",
      relation: "explains",
      label: "uses",
    },
    {
      id: "os4",
      source: "online-softmax",
      target: "numerical-stability",
      relation: "motivates",
      label: "preserves",
    },
  ],
};

function buildFallbackGraph(topic: string): ConceptGraph {
  const normalized = topic.toLowerCase().replace(/[^a-z0-9]+/g, "-");
  const rootId = normalized || "topic";

  return {
    id: `${rootId}-concept-map`,
    title: `${topic} Concept Map`,
    topic,
    description:
      "A mock concept map showing how this topic can be decomposed into learning-friendly child concepts.",
    layoutMode: "concept-map",
    rootId,
    nodes: [
      {
        id: rootId,
        label: topic,
        kind: "root",
        category: "Root concept",
        summary: `A generated learning map for ${topic}.`,
        support: "MEDIUM",
      },
      {
        id: `${rootId}-core-idea`,
        label: "Core idea",
        kind: "child",
        category: "Foundation",
        summary: "The central mechanism or definition that anchors the topic.",
        relationToParent: "This is the first concept to understand before exploring details.",
        support: "MEDIUM",
      },
      {
        id: `${rootId}-why-it-matters`,
        label: "Why it matters",
        kind: "child",
        category: "Motivation",
        summary: "The practical problem or learning reason that makes the topic useful.",
        relationToParent: "This explains why the root concept is worth learning.",
        support: "MEDIUM",
      },
      {
        id: `${rootId}-mechanism`,
        label: "How it works",
        kind: "child",
        category: "Mechanism",
        summary: "The process or internal structure that produces the result.",
        relationToParent: "This connects the root concept to its operational details.",
        support: "WEAK",
      },
      {
        id: `${rootId}-limits`,
        label: "Limitations",
        kind: "child",
        category: "Boundary",
        summary: "Where the concept breaks down, becomes costly, or needs qualification.",
        relationToParent: "This keeps the root concept from being overgeneralized.",
        support: "WEAK",
      },
    ],
    edges: [
      {
        id: `${rootId}-e1`,
        source: rootId,
        target: `${rootId}-core-idea`,
        relation: "explains",
        label: "defines",
      },
      {
        id: `${rootId}-e2`,
        source: rootId,
        target: `${rootId}-why-it-matters`,
        relation: "motivates",
        label: "motivates",
      },
      {
        id: `${rootId}-e3`,
        source: rootId,
        target: `${rootId}-mechanism`,
        relation: "explains",
        label: "works by",
      },
      {
        id: `${rootId}-e4`,
        source: rootId,
        target: `${rootId}-limits`,
        relation: "limits",
        label: "limited by",
      },
    ],
  };
}

export function getMockGraphForTopic(topic: string): ConceptGraph {
  const normalized = topic.toLowerCase();

  if (normalized.includes("online softmax") || normalized.includes("online-softmax")) {
    return onlineSoftmaxGraph;
  }

  if (normalized.includes("flashattention") || normalized.includes("flash attention")) {
    return flashAttentionGraph;
  }

  return buildFallbackGraph(topic);
}
