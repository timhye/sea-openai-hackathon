import { SupportLevel } from "@/types/conceptGraph";

const styles: Record<SupportLevel, string> = {
  STRONG: "bg-emerald-50 text-emerald-700 ring-emerald-600/15",
  MEDIUM: "bg-amber-50 text-amber-700 ring-amber-600/15",
  WEAK: "bg-rose-50 text-rose-700 ring-rose-600/15",
};

interface SupportBadgeProps {
  level: SupportLevel;
}

export function SupportBadge({ level }: SupportBadgeProps) {
  return (
    <span
      className={`rounded-full px-2.5 py-1 text-[10px] font-extrabold tracking-wide ring-1 ${styles[level]}`}
    >
      {level}
    </span>
  );
}
