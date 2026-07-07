"use client";

import { useAssets } from "@/hooks/useReferenceData";
import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { StatTile } from "@/components/ui/StatTile";

export default function AdminPage() {
  const { data: assets } = useAssets();
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">Admin</h1>
      <div className="grid gap-4 sm:grid-cols-3">
        <StatTile label="Assets" value={String(assets?.length ?? 0)} />
        <StatTile label="Exchanges" value="3" />
        <StatTile label="Indicators" value="8" />
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Assets</CardTitle>
        </CardHeader>
        <ul className="divide-y divide-border text-sm">
          {assets?.map((a) => (
            <li key={a.id} className="flex justify-between py-2">
              <span className="text-fg">{a.symbol}</span>
              <span className="text-subtle">{a.exchange}</span>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
