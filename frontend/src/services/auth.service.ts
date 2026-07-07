import type { LoginRequest, RegisterRequest, TokenPair } from "@/types/auth";
import type { ApiResponse } from "@/types/api";
import type { User } from "@/types/user";
import { apiClient, unwrap } from "./apiClient";
import { tokenStore } from "./tokenStore";

export const authService = {
  async register(payload: RegisterRequest): Promise<User> {
    const res = await apiClient.post<ApiResponse<User>>("/auth/register", payload);
    return unwrap(res);
  },

  async login(payload: LoginRequest): Promise<TokenPair> {
    const res = await apiClient.post<ApiResponse<TokenPair>>("/auth/login", payload);
    const tokens = unwrap(res);
    tokenStore.set(tokens.access_token, tokens.refresh_token);
    return tokens;
  },

  async me(): Promise<User> {
    const res = await apiClient.get<ApiResponse<User>>("/auth/me");
    return unwrap(res);
  },

  logout(): void {
    tokenStore.clear();
  },
};
