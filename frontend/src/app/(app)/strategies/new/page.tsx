"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";

import { useIndicators } from "@/hooks/useReferenceData";
import { useCreateStrategy } from "@/hooks/useStrategies";
import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Input, Select, Field } from "@/components/ui/Input";
import {
  RuleRow,
  draftToNode,
  operandOptions,
  type RuleDraft,
} from "@/components/strategy/RuleBuilder";
import type { Direction, IndicatorInstance, StrategyCreate } from "@/types/strategy";

const DEFAULT_DRAFT: RuleDraft = {
  leftRef: "price:close",
  op: "<",
  rightKind: "value",
  rightValue: 0,
  rightRef: "price:close",
};

export default function StrategyBuilderPage() {
  const router = useRouter();
  const { data: catalog = [] } = useIndicators();
  const create = useCreateStrategy();

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [direction, setDirection] = useState<Direction>("long_only");
  const [instances, setInstances] = useState<IndicatorInstance[]>([]);
  const [entry, setEntry] = useState<RuleDraft[]>([{ ...DEFAULT_DRAFT }]);
  const [exit, setExit] = useState<RuleDraft[]>([{ ...DEFAULT_DRAFT, op: ">" }]);
  const [stopLoss, setStopLoss] = useState<number | "">("");
  const [takeProfit, setTakeProfit] = useState<number | "">("");

  const options = useMemo(() => operandOptions(instances, catalog), [instances, catalog]);

  function addIndicator(slug: string) {
    const meta = catalog.find((c) => c.slug === slug);
    if (!meta) return;
    const count = instances.filter((i) => i.id === slug).length + 1;
    setInstances((prev) => [
      ...prev,
      { id: slug, instance: `${slug}_${count}`, params: { ...meta.default_params } },
    ]);
  }

  function submit() {
    const payload: StrategyCreate = {
      name,
      description: description || null,
      rules: {
        direction,
        indicators: instances,
        entry: { op: "and", conditions: entry.map(draftToNode) },
        exit: { op: "or", conditions: exit.map(draftToNode) },
        risk: {
          position_sizing: { type: "percent_equity", value: 100 },
          stop_loss_pct: stopLoss === "" ? null : Number(stopLoss),
          take_profit_pct: takeProfit === "" ? null : Number(takeProfit),
        },
      },
    };
    create.mutate(payload, { onSuccess: () => router.push("/strategies") });
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">Strategy builder</h1>

      <Card>
        <CardHeader>
          <CardTitle>Details</CardTitle>
        </CardHeader>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Name">
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="RSI Mean Reversion" />
          </Field>
          <Field label="Direction">
            <Select value={direction} onChange={(e) => setDirection(e.target.value as Direction)}>
              <option value="long_only">Long only</option>
              <option value="short_only">Short only</option>
              <option value="long_short">Long & short</option>
            </Select>
          </Field>
          <div className="sm:col-span-2">
            <Field label="Description (optional)">
              <Input value={description} onChange={(e) => setDescription(e.target.value)} />
            </Field>
          </div>
        </div>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Indicators</CardTitle>
          <Select className="w-48" value="" onChange={(e) => e.target.value && addIndicator(e.target.value)}>
            <option value="">+ Add indicator</option>
            {catalog.map((c) => (
              <option key={c.slug} value={c.slug}>
                {c.name}
              </option>
            ))}
          </Select>
        </CardHeader>
        {instances.length === 0 ? (
          <p className="text-sm text-muted">Add indicators to reference in your rules.</p>
        ) : (
          <ul className="space-y-2">
            {instances.map((inst, i) => (
              <li key={inst.instance} className="flex items-center justify-between rounded-lg bg-surface-2 px-3 py-2 text-sm">
                <span className="tabular">
                  {inst.instance} <span className="text-subtle">({JSON.stringify(inst.params)})</span>
                </span>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setInstances((prev) => prev.filter((_, j) => j !== i))}
                >
                  ✕
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <RuleGroup title="Entry rules (all must be true)" rules={entry} setRules={setEntry} options={options} />
      <RuleGroup title="Exit rules (any triggers exit)" rules={exit} setRules={setExit} options={options} />

      <Card>
        <CardHeader>
          <CardTitle>Risk</CardTitle>
        </CardHeader>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Stop loss %">
            <Input
              type="number"
              value={stopLoss}
              onChange={(e) => setStopLoss(e.target.value === "" ? "" : Number(e.target.value))}
              placeholder="e.g. 5"
            />
          </Field>
          <Field label="Take profit %">
            <Input
              type="number"
              value={takeProfit}
              onChange={(e) => setTakeProfit(e.target.value === "" ? "" : Number(e.target.value))}
              placeholder="optional"
            />
          </Field>
        </div>
      </Card>

      {create.isError ? (
        <p className="text-sm text-neg">
          Could not save — check that rule references match your indicators.
        </p>
      ) : null}

      <div className="flex justify-end gap-3">
        <Button variant="secondary" onClick={() => router.push("/strategies")}>
          Cancel
        </Button>
        <Button onClick={submit} disabled={!name || create.isPending}>
          {create.isPending ? "Saving…" : "Save strategy"}
        </Button>
      </div>
    </div>
  );
}

function RuleGroup({
  title,
  rules,
  setRules,
  options,
}: {
  title: string;
  rules: RuleDraft[];
  setRules: React.Dispatch<React.SetStateAction<RuleDraft[]>>;
  options: { value: string; label: string }[];
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <Button
          variant="secondary"
          size="sm"
          onClick={() => setRules((prev) => [...prev, { ...DEFAULT_DRAFT }])}
        >
          + Add rule
        </Button>
      </CardHeader>
      <div className="space-y-3">
        {rules.map((r, i) => (
          <RuleRow
            key={i}
            draft={r}
            options={options}
            onChange={(d) => setRules((prev) => prev.map((x, j) => (j === i ? d : x)))}
            onRemove={() => setRules((prev) => prev.filter((_, j) => j !== i))}
          />
        ))}
      </div>
    </Card>
  );
}
