"use client";

import { ConceptNode } from "@/types/conceptGraph";
import { useChatStore } from "@/store/useChatStore";
import { SupportBadge } from "@/components/SupportBadge";

interface ConceptSummaryListProps {
  concepts: ConceptNode[];
}

export function ConceptSummaryList({ concepts }: ConceptSummaryListProps) {
  const openNode = useChatStore((state) => state.openNode);

  return (
    <section className="px-6 pb-6">
      <div className="mb-3 text-sm font-extrabold text-slate-800">
        Key child concepts
      </div>

      <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
        {concepts.map((concept) => (
          <button
            key={concept.id}
            type="button"
            onClick={() => openNode(concept)}
            className="rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-sm transition hover:-translate-y-0.5 hover:border-indigo-300 hover:shadow-xl hover:shadow-slate-900/10"
          >
            <div className="mb-2 flex items-start justify-between gap-2">
              <span className="text-sm font-bold text-slate-950">
                {concept.label}
              </span>
              <SupportBadge level={concept.support} />
            </div>

            <p className="line-clamp-2 text-xs leading-5 text-slate-500">
              {concept.summary}
            </p>
          </button>
        ))}
      </div>
    </section>
  );
}
