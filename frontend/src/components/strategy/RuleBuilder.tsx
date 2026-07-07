"use client";

import type { ComparisonNode, ComparisonOp, Operand } from "@/types/strategy";
import type { Indicator } from "@/types/indicator";
import { Button } from "@/components/ui/Button";
import { Input, Select } from "@/components/ui/Input";

const OPERATORS: ComparisonOp[] = ["<", ">", "<=", ">=", "crosses_above", "crosses_below"];
const PRICE_FIELDS = ["open", "high", "low", "close", "volume"] as const;

export interface RuleDraft {
  leftRef: string; // "indicator:<instance>.<output>" | "price:<field>"
  op: ComparisonOp;
  rightKind: "value" | "operand";
  rightValue: number;
  rightRef: string;
}

export function draftToNode(d: RuleDraft): ComparisonNode {
  const left = operandFromRef(d.leftRef);
  const right: Operand =
    d.rightKind === "value" ? { type: "value", value: d.rightValue } : operandFromRef(d.rightRef);
  return { left, op: d.op, right };
}

function operandFromRef(ref: string): Operand {
  const [kind, rest] = ref.split(":");
  if (kind === "price") {
    return { type: "price", field: rest as (typeof PRICE_FIELDS)[number] };
  }
  return { type: "indicator", ref: rest };
}

/** Options for an operand dropdown: every declared indicator output + OHLCV fields. */
export function operandOptions(
  instances: { instance: string; id: string }[],
  catalog: Indicator[],
): { value: string; label: string }[] {
  const opts: { value: string; label: string }[] = [];
  for (const inst of instances) {
    const meta = catalog.find((c) => c.slug === inst.id);
    const outputs = outputsFor(meta);
    for (const out of outputs) {
      opts.push({ value: `indicator:${inst.instance}.${out}`, label: `${inst.instance}.${out}` });
    }
  }
  for (const f of PRICE_FIELDS) opts.push({ value: `price:${f}`, label: `price.${f}` });
  return opts;
}

// Minimal output map; the API also exposes outputs, but default_params keeps it light here.
function outputsFor(meta?: Indicator): string[] {
  if (!meta) return ["value"];
  switch (meta.slug) {
    case "macd":
      return ["macd", "signal", "hist"];
    case "bbands":
      return ["lower", "mid", "upper"];
    case "stoch_rsi":
      return ["k", "d"];
    default:
      return [meta.slug];
  }
}

export function RuleRow({
  draft,
  options,
  onChange,
  onRemove,
}: {
  draft: RuleDraft;
  options: { value: string; label: string }[];
  onChange: (d: RuleDraft) => void;
  onRemove: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Select
        className="w-40"
        value={draft.leftRef}
        onChange={(e) => onChange({ ...draft, leftRef: e.target.value })}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </Select>

      <Select
        className="w-40"
        value={draft.op}
        onChange={(e) => onChange({ ...draft, op: e.target.value as ComparisonOp })}
      >
        {OPERATORS.map((o) => (
          <option key={o} value={o}>
            {o}
          </option>
        ))}
      </Select>

      <Select
        className="w-28"
        value={draft.rightKind}
        onChange={(e) => onChange({ ...draft, rightKind: e.target.value as "value" | "operand" })}
      >
        <option value="value">value</option>
        <option value="operand">series</option>
      </Select>

      {draft.rightKind === "value" ? (
        <Input
          type="number"
          className="w-28"
          value={draft.rightValue}
          onChange={(e) => onChange({ ...draft, rightValue: Number(e.target.value) })}
        />
      ) : (
        <Select
          className="w-40"
          value={draft.rightRef}
          onChange={(e) => onChange({ ...draft, rightRef: e.target.value })}
        >
          {options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </Select>
      )}

      <Button variant="ghost" size="sm" onClick={onRemove} type="button">
        ✕
      </Button>
    </div>
  );
}
