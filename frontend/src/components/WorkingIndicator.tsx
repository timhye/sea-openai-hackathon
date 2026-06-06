"use client";

import { useEffect, useState } from "react";
import { useChatStore } from "@/store/useChatStore";

const steps = [
  "Thinking through the graph...",
  "Finding relevant concepts...",
  "Preparing answer...",
];

export function WorkingIndicator() {
  const [activeStep, setActiveStep] = useState(0);
  const graphStatus = useChatStore((state) => state.graphStatus);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setActiveStep((current) => Math.min(current + 1, steps.length - 1));
    }, 520);

    return () => window.clearInterval(timer);
  }, []);

  return (
    <div className="w-full max-w-xl rounded-3xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4 flex items-center gap-3">
        <div className="h-2.5 w-2.5 animate-pulse rounded-full bg-indigo-600" />
        <div className="text-sm font-semibold text-slate-800">
          {graphStatus || "Thinking through the graph..."}
        </div>
      </div>

      <div className="space-y-3">
        {steps.map((step, index) => {
          const isActive = index === activeStep;
          const isComplete = index < activeStep;

          return (
            <div
              key={step}
              className={`flex items-center gap-3 text-sm transition ${
                isActive ? "text-slate-900" : "text-slate-500"
              }`}
            >
              <div
                className={`flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold transition ${
                  isComplete
                    ? "bg-emerald-50 text-emerald-700"
                    : isActive
                      ? "bg-indigo-600 text-white shadow-md shadow-indigo-600/20"
                      : "bg-indigo-50 text-indigo-600"
                }`}
              >
                {index + 1}
              </div>
              {step}
            </div>
          );
        })}
      </div>
    </div>
  );
}
