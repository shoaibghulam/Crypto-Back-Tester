import Link from "next/link";

const features = [
  { title: "Visual strategy builder", body: "Compose entry/exit rules from indicators — no code." },
  { title: "8 built-in indicators", body: "SMA, EMA, RSI, MACD, Bollinger, ATR, VWAP, StochRSI." },
  { title: "Realistic costs", body: "Maker/taker fees and slippage modeled on every fill." },
  { title: "Institutional metrics", body: "Sharpe, profit factor, max drawdown, win rate, and more." },
  { title: "Interactive charts", body: "Candlesticks with trade markers, equity curve, drawdown." },
  { title: "Export anywhere", body: "Download results as CSV or JSON for further analysis." },
];

export default function LandingPage() {
  return (
    <main>
      {/* Hero — asymmetric, editorial */}
      <section className="mx-auto grid max-w-6xl gap-10 px-6 py-20 md:grid-cols-[1.1fr_0.9fr] md:px-10 md:py-28">
        <div className="flex flex-col justify-center">
          <span className="mb-4 inline-flex w-fit rounded-full border border-border px-3 py-1 text-xs text-muted">
            Backtesting for crypto traders
          </span>
          <h1 className="text-4xl font-semibold leading-[1.05] tracking-tight md:text-6xl">
            Test your strategy
            <br />
            <span className="text-accent">before</span> you risk a cent.
          </h1>
          <p className="mt-6 max-w-md text-lg text-muted">
            Build a strategy from technical indicators, run it against years of historical
            OHLCV data, and see exactly how it would have performed.
          </p>
          <div className="mt-8 flex gap-3">
            <Link
              href="/register"
              className="rounded-lg bg-accent px-5 py-2.5 font-medium text-accent-fg hover:opacity-90"
            >
              Start backtesting
            </Link>
            <Link
              href="/login"
              className="rounded-lg border border-border px-5 py-2.5 font-medium text-fg hover:bg-surface-2"
            >
              Sign in
            </Link>
          </div>
        </div>

        {/* Static visual placeholder (real candlestick demo wired later) */}
        <div className="relative flex min-h-64 items-end gap-1 overflow-hidden rounded-[var(--radius-card)] border border-border bg-surface p-6">
          {Array.from({ length: 28 }).map((_, i) => {
            const up = i % 3 !== 0;
            const h = 20 + ((i * 37) % 70);
            return (
              <div
                key={i}
                className={up ? "w-2 rounded-sm bg-pos/70" : "w-2 rounded-sm bg-neg/70"}
                style={{ height: `${h}%` }}
              />
            );
          })}
        </div>
      </section>

      {/* Feature bento */}
      <section className="mx-auto max-w-6xl px-6 pb-24 md:px-10">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {features.map((f) => (
            <div
              key={f.title}
              className="rounded-[var(--radius-card)] border border-border bg-surface p-6"
            >
              <h3 className="font-medium text-fg">{f.title}</h3>
              <p className="mt-2 text-sm text-muted">{f.body}</p>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
