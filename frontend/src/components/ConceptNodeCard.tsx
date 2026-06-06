"use client";

import { Handle, NodeProps, Position } from "@xyflow/react";
import { ConceptNode, NodeVisualRole } from "@/types/conceptGraph";
import { SupportBadge } from "@/components/SupportBadge";
import { useChatStore } from "@/store/useChatStore";
import { ConceptFlowNode } from "@/utils/elkLayout";

type ConceptNodeViewData = ConceptNode & {
  visualRole?: NodeVisualRole;
  isDimmed?: boolean;
  isNew?: boolean;
};

export function ConceptNodeCard({ data }: NodeProps<ConceptFlowNode>) {
  const node = data as ConceptNodeViewData;
  const openNode = useChatStore((state) => state.openNode);
  const isRoot = node.kind === "root";
  const roleLabel = getRoleLabel(node.visualRole);

  return (
    <div
      role="button"
      tabIndex={0}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          openNode(node);
        }
      }}
      className={[
        "group relative cursor-grab text-left transition-all duration-200 active:cursor-grabbing",
        "rounded-[22px] border bg-white/95",
        node.visualRole === "dimmed"
          ? "opacity-35 grayscale hover:opacity-60"
          : "hover:-translate-y-1 hover:border-indigo-300 hover:shadow-2xl hover:shadow-indigo-950/10",
        isRoot
          ? "w-[300px] border-indigo-200 bg-gradient-to-br from-white to-indigo-50 p-5 shadow-2xl shadow-indigo-900/10"
          : "w-[240px] border-slate-200/90 p-4 shadow-xl shadow-slate-900/5",
        getRoleClasses(node.visualRole),
      ].join(" ")}
    >
      <Handle
        className="opacity-0"
        id="target-top"
        type="target"
        position={Position.Top}
      />
      <Handle
        className="opacity-0"
        id="target-right"
        type="target"
        position={Position.Right}
      />
      <Handle
        className="opacity-0"
        id="target-bottom"
        type="target"
        position={Position.Bottom}
      />
      <Handle
        className="opacity-0"
        id="target-left"
        type="target"
        position={Position.Left}
      />

      <div className="mb-3 flex items-start justify-between gap-3">
        <div
          className={[
            "max-w-[150px] truncate rounded-full px-2.5 py-1 text-[10px] font-extrabold uppercase tracking-[0.14em]",
            isRoot ? "bg-indigo-600 text-white" : "bg-indigo-50 text-indigo-600",
          ].join(" ")}
          title={isRoot ? "Root" : node.category}
        >
          {isRoot ? "Root" : node.category}
        </div>

        <SupportBadge level={node.support} />
      </div>

      <div
        className={[
          "font-bold tracking-tight text-slate-950",
          isRoot ? "text-xl" : "text-[15px]",
        ].join(" ")}
      >
        {node.label}
      </div>

      <p
        className={[
          "mt-2 line-clamp-3 leading-5 text-slate-500",
          isRoot ? "text-sm" : "text-xs",
        ].join(" ")}
      >
        {node.summary}
      </p>

      <div className="mt-4 flex items-center justify-between gap-3">
        <div className="text-xs font-bold text-indigo-600 opacity-0 transition group-hover:opacity-100">
          Inspect concept
        </div>

        {roleLabel ? (
          <div
            className={[
              "rounded-full px-2 py-1 text-[10px] font-extrabold uppercase tracking-[0.12em]",
              node.visualRole === "new"
                ? "bg-sky-50 text-sky-700"
                : "bg-indigo-50 text-indigo-600",
            ].join(" ")}
          >
            {roleLabel}
          </div>
        ) : null}
      </div>

      <Handle
        className="opacity-0"
        id="source-top"
        type="source"
        position={Position.Top}
      />
      <Handle
        className="opacity-0"
        id="source-right"
        type="source"
        position={Position.Right}
      />
      <Handle
        className="opacity-0"
        id="source-bottom"
        type="source"
        position={Position.Bottom}
      />
      <Handle
        className="opacity-0"
        id="source-left"
        type="source"
        position={Position.Left}
      />
    </div>
  );
}

function getRoleClasses(visualRole?: NodeVisualRole) {
  switch (visualRole) {
    case "selected":
      return "border-indigo-500 ring-4 ring-indigo-100 shadow-2xl shadow-indigo-900/20";
    case "answer_node":
      return "border-emerald-400 ring-4 ring-emerald-100 shadow-2xl shadow-emerald-900/10";
    case "new":
      return "border-sky-400 ring-4 ring-sky-100 shadow-2xl shadow-sky-900/10";
    case "focused":
      return "border-indigo-300 shadow-2xl shadow-indigo-950/10";
    case "dimmed":
      return "border-slate-200 bg-slate-50 shadow-none";
    case "context":
    default:
      return "";
  }
}

function getRoleLabel(visualRole?: NodeVisualRole) {
  switch (visualRole) {
    case "answer_node":
      return "Answer";
    case "selected":
      return "Selected";
    case "new":
      return "New";
    default:
      return "";
  }
}
