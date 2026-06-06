"use client";

import { BarChart3, FileText, Link2, Table2, Terminal } from "lucide-react";
import { ExecutionArtifact } from "@/types/taskRun";
import {
  fileLabelFromArtifact,
  formatArtifactData,
  linkFromArtifact,
  tableFromArtifact,
} from "@/utils/artifacts";

interface ArtifactRendererProps {
  artifacts: ExecutionArtifact[];
}

export function ArtifactRenderer({ artifacts }: ArtifactRendererProps) {
  if (artifacts.length === 0) return null;

  return (
    <div className="mt-3 space-y-3">
      {artifacts.map((artifact) => (
        <article
          key={artifact.id}
          className="overflow-hidden rounded-lg border border-slate-200 bg-slate-50"
        >
          <div className="flex items-center gap-2 border-b border-slate-200 bg-white px-3 py-2">
            <ArtifactIcon type={artifact.type} />
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold text-slate-800">
                {artifact.title}
              </div>
              <div className="text-xs text-slate-500">
                {artifact.type} - {artifact.step_id}
              </div>
            </div>
          </div>
          <div className="p-3 text-sm text-slate-700">
            <ArtifactBody artifact={artifact} />
          </div>
        </article>
      ))}
    </div>
  );
}

function ArtifactIcon({ type }: { type: ExecutionArtifact["type"] }) {
  const className = "h-4 w-4 shrink-0 text-slate-500";

  if (type === "table") return <Table2 className={className} aria-hidden="true" />;
  if (type === "link") return <Link2 className={className} aria-hidden="true" />;
  if (type === "chart") return <BarChart3 className={className} aria-hidden="true" />;
  if (type === "tool_log") return <Terminal className={className} aria-hidden="true" />;
  return <FileText className={className} aria-hidden="true" />;
}

function ArtifactBody({ artifact }: { artifact: ExecutionArtifact }) {
  if (artifact.type === "table") {
    const table = tableFromArtifact(artifact.data);
    if (!table) return <Preformatted value={formatArtifactData(artifact.data)} />;

    return (
      <div className="overflow-x-auto">
        <table className="w-full min-w-[420px] border-collapse text-left text-xs">
          <thead>
            <tr>
              {table.columns.map((column) => (
                <th
                  key={column}
                  className="border-b border-slate-200 px-2 py-1.5 font-semibold text-slate-600"
                >
                  {column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {table.rows.map((row, index) => (
              <tr key={index}>
                {table.columns.map((column) => (
                  <td key={column} className="border-b border-slate-200 px-2 py-1.5">
                    {formatArtifactData(row[column] as ExecutionArtifact["data"])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  if (artifact.type === "link") {
    const href = linkFromArtifact(artifact.data);
    if (!href) return <span className="text-slate-500">Invalid or unsupported link.</span>;

    return (
      <a
        href={href}
        target="_blank"
        rel="noreferrer"
        className="break-all font-medium text-indigo-700 hover:text-indigo-900"
      >
        {href}
      </a>
    );
  }

  if (artifact.type === "file") {
    return (
      <div className="font-medium text-slate-800">
        {fileLabelFromArtifact(artifact.data)}
      </div>
    );
  }

  return <Preformatted value={formatArtifactData(artifact.data)} />;
}

function Preformatted({ value }: { value: string }) {
  return (
    <pre className="max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-md bg-white p-3 font-mono text-xs leading-5 text-slate-700">
      {value}
    </pre>
  );
}
