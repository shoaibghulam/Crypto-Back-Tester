// Token storage strategy (docs/03 §6, adapted for a JSON-token backend MVP):
//  - access token: in memory only (XSS-resistant, lost on reload → refreshed).
//  - refresh token: localStorage (survives reload) so we can re-mint access.
//  - a non-sensitive presence cookie `rt` lets Edge middleware do its cheap
//    redirect check without reading the token itself.
//
// Production hardening (documented): move the refresh token to an httpOnly
// cookie set by the backend and drop localStorage entirely.

const REFRESH_KEY = "cbt.refresh";
const PRESENCE_COOKIE = "rt";

let accessToken: string | null = null;

export const tokenStore = {
  getAccess(): string | null {
    return accessToken;
  },
  getRefresh(): string | null {
    if (typeof window === "undefined") return null;
    return window.localStorage.getItem(REFRESH_KEY);
  },
  set(access: string, refresh: string): void {
    accessToken = access;
    if (typeof window !== "undefined") {
      window.localStorage.setItem(REFRESH_KEY, refresh);
      // presence flag only — not the token value
      document.cookie = `${PRESENCE_COOKIE}=1; path=/; SameSite=Lax`;
    }
  },
  setAccess(access: string): void {
    accessToken = access;
  },
  clear(): void {
    accessToken = null;
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(REFRESH_KEY);
      document.cookie = `${PRESENCE_COOKIE}=; path=/; Max-Age=0; SameSite=Lax`;
    }
  },
  hasSession(): boolean {
    return Boolean(accessToken) || Boolean(this.getRefresh());
  },
};
