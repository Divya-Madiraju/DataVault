const TOKEN_KEY = "datavault_access_token";
const REFRESH_KEY = "datavault_refresh_token";
const ORG_KEY = "datavault_org_id";

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export const tokenStore = {
  getAccess: () => localStorage.getItem(TOKEN_KEY),
  getRefresh: () => localStorage.getItem(REFRESH_KEY),
  getOrgId: () => localStorage.getItem(ORG_KEY),
  setSession: (access: string, refresh: string, orgId?: string | null) => {
    localStorage.setItem(TOKEN_KEY, access);
    localStorage.setItem(REFRESH_KEY, refresh);
    if (orgId) localStorage.setItem(ORG_KEY, orgId);
  },
  setOrgId: (orgId: string) => localStorage.setItem(ORG_KEY, orgId),
  clear: () => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_KEY);
    localStorage.removeItem(ORG_KEY);
  },
};

const API_BASE = "/api/v1";
export const UNAUTHORIZED_EVENT = "datavault:unauthorized";

let refreshPromise: Promise<boolean> | null = null;

async function attemptRefresh(): Promise<boolean> {
  const refresh = tokenStore.getRefresh();
  if (!refresh) return false;
  try {
    const res = await fetch(`${API_BASE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
    });
    if (!res.ok) {
      tokenStore.clear();
      return false;
    }
    const data = (await res.json()) as {
      access_token?: string;
      refresh_token?: string;
      organization_id?: string;
    };
    if (data.access_token && data.refresh_token) {
      tokenStore.setSession(data.access_token, data.refresh_token, data.organization_id);
      return true;
    }
    return false;
  } catch {
    return false;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true,
): Promise<T> {
  const headers = new Headers(options.headers);
  const access = tokenStore.getAccess();
  const orgId = tokenStore.getOrgId();
  if (access && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${access}`);
  }
  if (orgId && !headers.has("X-Organization-ID")) {
    headers.set("X-Organization-ID", orgId);
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 401 && retryOn401 && !path.startsWith("/auth/login") && !path.startsWith("/auth/refresh")) {
    if (!refreshPromise) {
      refreshPromise = attemptRefresh().finally(() => {
        refreshPromise = null;
      });
    }
    const refreshed = await refreshPromise;
    if (refreshed) {
      return apiFetch<T>(path, options, false);
    }
    tokenStore.clear();
    if (typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
    }
  }

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    let code = "http_error";
    let details: unknown;
    try {
      const json = (await res.json()) as {
        error?: { code?: string; message?: string; details?: unknown };
      };
      if (json.error) {
        code = json.error.code ?? code;
        message = json.error.message ?? message;
        details = json.error.details;
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(res.status, code, message, details);
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export async function apiDownload(path: string, fallbackFilename: string): Promise<void> {
  const headers = new Headers();
  const access = tokenStore.getAccess();
  const orgId = tokenStore.getOrgId();
  if (access) headers.set("Authorization", `Bearer ${access}`);
  if (orgId) headers.set("X-Organization-ID", orgId);

  const res = await fetch(`${API_BASE}${path}`, { headers });
  if (!res.ok) {
    throw new ApiError(res.status, "download_failed", `Download failed (${res.status})`);
  }
  const blob = await res.blob();
  const cd = res.headers.get("content-disposition") ?? "";
  const match = /filename="([^"]+)"/.exec(cd);
  const filename = match?.[1] ?? fallbackFilename;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
