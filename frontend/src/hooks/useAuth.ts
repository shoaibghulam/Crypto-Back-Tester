"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";

import { authService } from "@/services/auth.service";
import { tokenStore } from "@/services/tokenStore";
import { queryKeys } from "@/services/queryKeys";
import type { LoginRequest, RegisterRequest } from "@/types/auth";

export function useCurrentUser() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: () => authService.me(),
    enabled: tokenStore.hasSession(),
    retry: false,
  });
}

export function useLogin() {
  const router = useRouter();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: LoginRequest) => authService.login(payload),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: queryKeys.me });
      router.push("/dashboard");
    },
  });
}

export function useRegister() {
  const router = useRouter();
  return useMutation({
    mutationFn: (payload: RegisterRequest) => authService.register(payload),
    onSuccess: () => router.push("/login?registered=1"),
  });
}

export function useLogout() {
  const router = useRouter();
  const qc = useQueryClient();
  return () => {
    authService.logout();
    qc.clear();
    router.push("/login");
  };
}
