import { cn } from "@/utils/tokens";

interface Props {
  label: string;
  value: string;
  tone?: "pos" | "neg" | "flat";
  hint?: string;
}

const toneClass: Record<NonNullable<Props["tone"]>, string> = {
  pos: "text-pos",
  neg: "text-neg",
  flat: "text-fg",
};

export function StatTile({ label, value, tone = "flat", hint }: Props) {
  return (
    <div className="rounded-[var(--radius-card)] border border-border bg-surface p-4">
      <div className="text-xs uppercase tracking-wide text-subtle">{label}</div>
      <div className={cn("tabular mt-2 text-2xl font-semibold", toneClass[tone])}>{value}</div>
      {hint ? <div className="mt-1 text-xs text-muted">{hint}</div> : null}
    </div>
  );
}
