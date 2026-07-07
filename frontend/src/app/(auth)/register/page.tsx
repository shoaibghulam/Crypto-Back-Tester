"use client";

import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import Link from "next/link";

import { useRegister } from "@/hooks/useAuth";
import { Button } from "@/components/ui/Button";
import { Input, Field } from "@/components/ui/Input";
import { Card } from "@/components/ui/Card";

const schema = z.object({
  full_name: z.string().max(120).optional(),
  email: z.string().email(),
  password: z.string().min(8, "At least 8 characters"),
});
type FormValues = z.infer<typeof schema>;

export default function RegisterPage() {
  const registerMut = useRegister();
  const { register, handleSubmit, formState } = useForm<FormValues>({
    resolver: zodResolver(schema),
  });

  return (
    <Card>
      <h1 className="text-xl font-semibold">Create account</h1>
      <p className="mt-1 text-sm text-muted">Start testing strategies in minutes.</p>

      <form className="mt-6 space-y-4" onSubmit={handleSubmit((v) => registerMut.mutate(v))}>
        <Field label="Full name (optional)">
          <Input type="text" autoComplete="name" {...register("full_name")} />
        </Field>
        <Field label="Email">
          <Input type="email" autoComplete="email" {...register("email")} />
        </Field>
        <Field label="Password">
          <Input type="password" autoComplete="new-password" {...register("password")} />
          {formState.errors.password ? (
            <span className="text-xs text-neg">{formState.errors.password.message}</span>
          ) : null}
        </Field>

        {registerMut.isError ? (
          <p className="text-sm text-neg">Could not create account — email may be taken.</p>
        ) : null}

        <Button type="submit" className="w-full" disabled={registerMut.isPending}>
          {registerMut.isPending ? "Creating…" : "Create account"}
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-muted">
        Already have an account?{" "}
        <Link href="/login" className="text-accent hover:underline">
          Sign in
        </Link>
      </p>
    </Card>
  );
}
