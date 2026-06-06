import { ExecutionArtifact } from "@/types/taskRun";

export interface RenderableTable {
  columns: string[];
  rows: Array<Record<string, unknown>>;
}

export function formatArtifactData(data: ExecutionArtifact["data"]): string {
  if (typeof data === "string") return data;
  if (
    typeof data === "number" ||
    typeof data === "boolean" ||
    data === null
  ) {
    return String(data);
  }

  return JSON.stringify(data, null, 2);
}

export function tableFromArtifact(
  data: ExecutionArtifact["data"],
): RenderableTable | null {
  if (!data || typeof data !== "object" || Array.isArray(data)) return null;

  const record = data as Record<string, unknown>;
  const rows = Array.isArray(record.rows) ? record.rows : [];
  const columns = Array.isArray(record.columns) ? record.columns : [];
  const safeColumns = columns.filter(
    (column): column is string => typeof column === "string",
  );
  const safeRows = rows.filter(
    (row): row is Record<string, unknown> =>
      Boolean(row) && typeof row === "object" && !Array.isArray(row),
  );

  if (safeColumns.length === 0 || safeRows.length === 0) return null;
  return { columns: safeColumns, rows: safeRows };
}

export function linkFromArtifact(data: ExecutionArtifact["data"]): string | null {
  const href =
    typeof data === "string"
      ? data
      : data && typeof data === "object" && !Array.isArray(data)
        ? (data as Record<string, unknown>).url
        : null;

  if (typeof href !== "string") return null;

  try {
    const url = new URL(href);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

export function fileLabelFromArtifact(data: ExecutionArtifact["data"]): string {
  if (typeof data === "string") return data;
  if (!data || typeof data !== "object" || Array.isArray(data)) return "Generated file";

  const record = data as Record<string, unknown>;
  const filename = record.filename ?? record.path ?? record.name;
  return typeof filename === "string" && filename.trim()
    ? filename
    : "Generated file";
}
