"use client";

import { useCurrentUser } from "@/hooks/useAuth";
import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { Skeleton } from "@/components/ui/States";

export default function SettingsPage() {
  const { data: user, isLoading } = useCurrentUser();
  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
      <Card>
        <CardHeader>
          <CardTitle>Account</CardTitle>
        </CardHeader>
        {isLoading || !user ? (
          <Skeleton className="h-24" />
        ) : (
          <dl className="grid grid-cols-[120px_1fr] gap-y-3 text-sm">
            <dt className="text-subtle">Email</dt>
            <dd className="text-fg">{user.email}</dd>
            <dt className="text-subtle">Name</dt>
            <dd className="text-fg">{user.full_name ?? "—"}</dd>
            <dt className="text-subtle">Role</dt>
            <dd className="capitalize text-fg">{user.role}</dd>
            <dt className="text-subtle">Verified</dt>
            <dd className="text-fg">{user.is_verified ? "Yes" : "No"}</dd>
          </dl>
        )}
      </Card>
    </div>
  );
}
