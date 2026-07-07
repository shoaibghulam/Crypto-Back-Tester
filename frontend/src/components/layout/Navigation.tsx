"use client";

import { useCurrentUser, useLogout } from "@/hooks/useAuth";
import { Button } from "@/components/ui/Button";

export function Navigation() {
  const { data: user } = useCurrentUser();
  const logout = useLogout();

  return (
    <header className="flex h-16 items-center justify-between border-b border-border bg-surface px-6">
      <div className="text-sm text-muted">
        {user ? (
          <>
            Signed in as <span className="text-fg">{user.email}</span>
          </>
        ) : (
          " "
        )}
      </div>
      <div className="flex items-center gap-3">
        {user ? (
          <span className="rounded-full bg-surface-2 px-2.5 py-0.5 text-xs capitalize text-muted">
            {user.role}
          </span>
        ) : null}
        <Button variant="ghost" size="sm" onClick={logout}>
          Log out
        </Button>
      </div>
    </header>
  );
}
