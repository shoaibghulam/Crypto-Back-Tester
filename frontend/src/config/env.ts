// Typed environment access. NEXT_PUBLIC_* vars are inlined at build time.

export const env = {
  apiUrl: process.env.NEXT_PUBLIC_API_URL ?? "/api/v1",
} as const;
