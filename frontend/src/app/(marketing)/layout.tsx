import Link from "next/link";

export default function MarketingLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen">
      <header className="flex h-16 items-center justify-between border-b border-border px-6 md:px-10">
        <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight">
          <span className="text-accent">◈</span> Backtester
        </Link>
        <nav className="flex items-center gap-4 text-sm">
          <Link href="/login" className="text-muted hover:text-fg">
            Sign in
          </Link>
          <Link
            href="/register"
            className="rounded-lg bg-accent px-3 py-1.5 font-medium text-accent-fg hover:opacity-90"
          >
            Get started
          </Link>
        </nav>
      </header>
      {children}
      <footer className="border-t border-border px-6 py-8 text-center text-sm text-subtle md:px-10">
        Built for strategy testing on historical crypto data. Not financial advice.
      </footer>
    </div>
  );
}
