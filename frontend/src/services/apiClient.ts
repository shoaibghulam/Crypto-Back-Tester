import axios, {
  AxiosError,
  type AxiosInstance,
  type InternalAxiosRequestConfig,
} from "axios";

import { env } from "@/config/env";
import type { ApiResponse } from "@/types/api";
import { tokenStore } from "./tokenStore";

export const apiClient: AxiosInstance = axios.create({
  baseURL: env.apiUrl,
  headers: { "Content-Type": "application/json" },
});

// Attach the access token to every request.
apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = tokenStore.getAccess();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Refresh-on-401: single shared in-flight refresh so concurrent 401s don't
// stampede the refresh endpoint. On failure, clear the session.
let refreshPromise: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  const refresh = tokenStore.getRefresh();
  if (!refresh) return null;
  try {
    const { data } = await axios.post<ApiResponse<{ access_token: string; refresh_token: string }>>(
      `${env.apiUrl}/auth/refresh`,
      { refresh_token: refresh },
    );
    const tokens = data.data;
    if (!tokens) return null;
    tokenStore.set(tokens.access_token, tokens.refresh_token);
    return tokens.access_token;
  } catch {
    tokenStore.clear();
    return null;
  }
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as InternalAxiosRequestConfig & { _retry?: boolean };
    // Only skip the refresh dance for the credential endpoints themselves — a
    // 401 there is a real auth failure, not an expired access token. Protected
    // endpoints like /auth/me MUST trigger a refresh + retry.
    const url = original?.url ?? "";
    const isCredentialEndpoint =
      url.includes("/auth/login") ||
      url.includes("/auth/refresh") ||
      url.includes("/auth/register");

    if (error.response?.status === 401 && original && !original._retry && !isCredentialEndpoint) {
      original._retry = true;
      refreshPromise = refreshPromise ?? refreshAccessToken();
      const newToken = await refreshPromise;
      refreshPromise = null;
      if (newToken) {
        original.headers.Authorization = `Bearer ${newToken}`;
        return apiClient(original);
      }
      // Refresh failed — bubble up so the app can redirect to /login.
      if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  },
);

/** Unwrap the {success,data,error} envelope, throwing a useful message on error. */
export function unwrap<T>(res: { data: ApiResponse<T> }): T {
  const body = res.data;
  if (!body.success || body.data === null) {
    throw new Error(body.error?.message ?? "Request failed");
  }
  return body.data;
}
