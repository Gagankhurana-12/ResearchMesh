import type { ApiErrorResponse, HealthResponse } from "../types/api";

const rawBaseUrl =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim() ||
  "http://localhost:8000/api/v1";

export const API_BASE_URL = rawBaseUrl.replace(/\/+$/, "");

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string | null;
  readonly details?: unknown;

  constructor(
    message: string,
    options: {
      status: number;
      code: string;
      requestId?: string | null;
      details?: unknown;
    },
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = options.status;
    this.code = options.code;
    this.requestId = options.requestId;
    this.details = options.details;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;

  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.headers ?? {}),
      },
    });
  } catch (err) {
    throw new ApiClientError(
      err instanceof Error
        ? `Unable to reach backend API (${err.message}).`
        : "Unable to reach backend API.",
      {
        status: 0,
        code: "network_error",
      },
    );
  }

  if (!response.ok) {
    let parsedError: ApiErrorResponse | null = null;
    try {
      parsedError = (await response.json()) as ApiErrorResponse;
    } catch {
      parsedError = null;
    }

    if (parsedError?.error) {
      throw new ApiClientError(parsedError.error.message, {
        status: response.status,
        code: parsedError.error.code,
        requestId: parsedError.error.request_id,
        details: parsedError.error.details,
      });
    }

    throw new ApiClientError(`Request failed with HTTP ${response.status}.`, {
      status: response.status,
      code: "http_error",
    });
  }

  return (await response.json()) as T;
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health", { signal });
}
