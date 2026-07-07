"use client";

import { Suspense } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { useLogin } from "@/hooks/useAuth";
import { Button } from "@/components/ui/Button";
import { Input, Field } from "@/components/ui/Input";
import { Card } from "@/components/ui/Card";

const schema = z.object({
  email: z.string().email(),
  password: z.string().min(1, "Password is required"),
});
type FormValues = z.infer<typeof schema>;

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginForm />
    </Suspense>
  );
}

function LoginForm() {
  const login = useLogin();
  const params = useSearchParams();
  const justRegistered = params.get("registered") === "1";

  const { register, handleSubmit, formState } = useForm<FormValues>({
    resolver: zodResolver(schema),
  });

  return (
    <Card>
      <h1 className="text-xl font-semibold">Sign in</h1>
      <p className="mt-1 text-sm text-muted">Access your backtesting workspace.</p>

      {justRegistered ? (
        <p className="mt-4 rounded-lg bg-pos/10 px-3 py-2 text-sm text-pos">
          Account created — sign in to continue.
        </p>
      ) : null}

      <form
        className="mt-6 space-y-4"
        onSubmit={handleSubmit((v) => login.mutate(v))}
      >
        <Field label="Email">
          <Input type="email" autoComplete="email" {...register("email")} />
        </Field>
        <Field label="Password">
          <Input type="password" autoComplete="current-password" {...register("password")} />
        </Field>

        {login.isError ? (
          <p className="text-sm text-neg">Invalid email or password.</p>
        ) : null}

        <Button type="submit" className="w-full" disabled={formState.isSubmitting || login.isPending}>
          {login.isPending ? "Signing in…" : "Sign in"}
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-muted">
        No account?{" "}
        <Link href="/register" className="text-accent hover:underline">
          Create one
        </Link>
      </p>
    </Card>
  );
}
