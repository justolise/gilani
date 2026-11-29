import { API_ENDPOINTS } from "./endpoints";
import type { components } from "./schema";

export type MeResponse = components["schemas"]["MeResponse"];
export type MeUpdateRequest = components["schemas"]["MeUpdateRequest"];

export interface ApiErrorDetail {
  code: string;
  message: string;
  request_id?: string;
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;

  constructor(status: number, detail: ApiErrorDetail) {
    super(detail.message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = detail.code;
    this.requestId = detail.request_id;
  }
}

function resolveBaseUrl(explicitBaseUrl?: string): string {
  const baseUrl = explicitBaseUrl ?? import.meta.env.VITE_API_BASE_URL;
  if (!baseUrl) {
    throw new Error("VITE_API_BASE_URL environment variable is required.");
  }
  return baseUrl.replace(/\/+$/, "");
}

export interface ApiClientOptions {
  baseUrl?: string;
  getAccessToken: () => Promise<string | null> | string | null;
}

export class GilaniApiClient {
  private readonly baseUrl: string;
  private readonly getAccessToken: () => Promise<string | null> | string | null;

  constructor(options: ApiClientOptions) {
    this.baseUrl = resolveBaseUrl(options.baseUrl);
    this.getAccessToken = options.getAccessToken;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const token = await this.getAccessToken();
    const headers = new Headers(init.headers);
    headers.set("Accept", "application/json");
    if (init.body !== undefined && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    const response = await fetch(`${this.baseUrl}${path}`, {
      ...init,
      headers,
    });

    if (!response.ok) {
      let detail: ApiErrorDetail = {
        code: "HTTP_ERROR",
        message: `Request failed with status ${response.status}`,
      };
      try {
        const body = (await response.json()) as { error?: ApiErrorDetail };
        if (body?.error) {
          detail = body.error;
        }
      } catch {
        // Non-JSON error response; keep fallback detail.
      }
      throw new ApiClientError(response.status, detail);
    }

    return (await response.json()) as T;
  }

  getMe(): Promise<MeResponse> {
    return this.request<MeResponse>(API_ENDPOINTS.identity.me, { method: "GET" });
  }

  updateMe(payload: MeUpdateRequest): Promise<MeResponse> {
    return this.request<MeResponse>(API_ENDPOINTS.identity.me, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }
}
