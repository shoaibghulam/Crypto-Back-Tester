import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";

const plans = [
  { name: "Free", price: "$0", features: ["3 strategies", "1m–1d timeframes", "CSV export"] },
  { name: "Pro", price: "$29/mo", features: ["Unlimited strategies", "Priority runs", "All exports"] },
  { name: "Enterprise", price: "Contact", features: ["Team accounts", "SLA", "Dedicated support"] },
];

export default function BillingPage() {
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">Billing</h1>
      <p className="text-sm text-muted">
        Subscription management is not yet wired to a payment provider (see docs — Stripe is the
        planned integration).
      </p>
      <div className="grid gap-4 md:grid-cols-3">
        {plans.map((p) => (
          <Card key={p.name}>
            <CardHeader>
              <CardTitle>{p.name}</CardTitle>
            </CardHeader>
            <div className="tabular text-3xl font-semibold">{p.price}</div>
            <ul className="mt-4 space-y-2 text-sm text-muted">
              {p.features.map((f) => (
                <li key={f}>• {f}</li>
              ))}
            </ul>
            <Button className="mt-6 w-full" variant="secondary" disabled>
              Coming soon
            </Button>
          </Card>
        ))}
      </div>
    </div>
  );
}
