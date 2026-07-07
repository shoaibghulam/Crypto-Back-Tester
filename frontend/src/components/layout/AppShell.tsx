"use client";

import { type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useCurrentUser } from "@/hooks/useAuth";
import { tokenStore } from "@/services/tokenStore";
import { Sidebar } from "./Sidebar";
import { Navigation } from "./Navigation";
import { Spinner } from "@/components/ui/States";

/**
 * Client-side auth boundary for the authenticated shell. Middleware already
 * redirected token-less visitors; this re-checks by loading the current user
 * and bounces to /login if the session is invalid (defense in depth).
 */
export function AppShell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const { data: user, isLoading, isError } = useCurrentUser();

  useEffect(() => {
    if (!tokenStore.hasSession() || isError) {
      router.replace("/login");
    }
  }, [isError, router]);

  if (isLoading || !user) {
    return (
      <div className="flex h-screen items-center justify-center">
        <Spinner />
      </div>
    );
  }

  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar role={user.role} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Navigation />
        <main className="flex-1 overflow-y-auto p-6">{children}</main>
      </div>
    </div>
  );
}
