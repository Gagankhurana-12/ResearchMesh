import type {
  ApiErrorResponse,
  ChatAskRequest,
  ChatAskResponse,
  ConversationDetailResponse,
  ConversationSummaryResponse,
  GapDiscoveryRequest,
  GapDiscoveryResponse,
  HealthResponse,
  LoginRequest,
  PaperCompareRequest,
  PaperComparisonResponse,
  PaperDetailResponse,
  PaperInsightResponse,
  PaperResponse,
  PaperStatusResponse,
  RegisterRequest,
  TokenResponse,
  UserResponse,
  WorkspaceCreateRequest,
  WorkspaceResponse,
  WorkspaceUpdateRequest,
} from "../types/api";

const rawBaseUrl =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim() ||
  "http://localhost:8000/api/v1";

export const API_BASE_URL = rawBaseUrl.replace(/\/+$/, "");

let unauthorizedHandler: (() => void) | null = null;

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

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

function buildErrorFromPayload(
  status: number,
  rawBody: string,
): ApiClientError {
  try {
    const parsed = JSON.parse(rawBody) as ApiErrorResponse;
    if (parsed?.error) {
      return new ApiClientError(parsed.error.message, {
        status,
        code: parsed.error.code,
        requestId: parsed.error.request_id,
        details: parsed.error.details,
      });
    }
  } catch {
    // Non-JSON response fallback
  }
  return new ApiClientError(`Request failed with HTTP ${status}.`, {
    status,
    code: "http_error",
  });
}

async function requestJson<T>(
  path: string,
  options: {
    method?: string;
    token?: string | null;
    body?: unknown;
    signal?: AbortSignal;
    notifyUnauthorized?: boolean;
  } = {},
): Promise<T> {
  const {
    method = "GET",
    token,
    body,
    signal,
    notifyUnauthorized = true,
  } = options;
  const url = `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;

  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch (err) {
    throw new ApiClientError(
      err instanceof Error
        ? `Unable to reach backend API (${err.message}).`
        : "Unable to reach backend API.",
      { status: 0, code: "network_error" },
    );
  }

  if (!response.ok) {
    const rawText = await response.text();
    const error = buildErrorFromPayload(response.status, rawText);
    if (response.status === 401 && notifyUnauthorized && token) {
      unauthorizedHandler?.();
    }
    throw error;
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

// --- System Health ---
export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health", {
    signal,
    notifyUnauthorized: false,
  });
}

// --- Auth ---
export function registerUser(payload: RegisterRequest): Promise<UserResponse> {
  return requestJson<UserResponse>("/auth/register", {
    method: "POST",
    body: payload,
    notifyUnauthorized: false,
  });
}

export function loginUser(payload: LoginRequest): Promise<TokenResponse> {
  return requestJson<TokenResponse>("/auth/login", {
    method: "POST",
    body: payload,
    notifyUnauthorized: false,
  });
}

export function fetchCurrentUser(
  token: string,
  signal?: AbortSignal,
): Promise<UserResponse> {
  return requestJson<UserResponse>("/auth/me", { token, signal });
}

// --- Workspaces ---
export function listWorkspaces(
  token: string,
  signal?: AbortSignal,
): Promise<WorkspaceResponse[]> {
  return requestJson<WorkspaceResponse[]>("/workspaces", { token, signal });
}

export function createWorkspace(
  token: string,
  payload: WorkspaceCreateRequest,
): Promise<WorkspaceResponse> {
  return requestJson<WorkspaceResponse>("/workspaces", {
    method: "POST",
    token,
    body: payload,
  });
}

export function getWorkspace(
  token: string,
  workspaceId: string,
  signal?: AbortSignal,
): Promise<WorkspaceResponse> {
  return requestJson<WorkspaceResponse>(`/workspaces/${workspaceId}`, {
    token,
    signal,
  });
}

export function updateWorkspace(
  token: string,
  workspaceId: string,
  payload: WorkspaceUpdateRequest,
): Promise<WorkspaceResponse> {
  return requestJson<WorkspaceResponse>(`/workspaces/${workspaceId}`, {
    method: "PATCH",
    token,
    body: payload,
  });
}

export function deleteWorkspace(
  token: string,
  workspaceId: string,
): Promise<void> {
  return requestJson<void>(`/workspaces/${workspaceId}`, {
    method: "DELETE",
    token,
  });
}

// --- Papers & Upload ---
export function listPapers(
  token: string,
  workspaceId: string,
  signal?: AbortSignal,
): Promise<PaperResponse[]> {
  return requestJson<PaperResponse[]>(`/workspaces/${workspaceId}/papers`, {
    token,
    signal,
  });
}

export function getPaperDetail(
  token: string,
  workspaceId: string,
  paperId: string,
  signal?: AbortSignal,
): Promise<PaperDetailResponse> {
  return requestJson<PaperDetailResponse>(
    `/workspaces/${workspaceId}/papers/${paperId}`,
    { token, signal },
  );
}

export function getPaperStatus(
  token: string,
  workspaceId: string,
  paperId: string,
  signal?: AbortSignal,
): Promise<PaperStatusResponse> {
  return requestJson<PaperStatusResponse>(
    `/workspaces/${workspaceId}/papers/${paperId}/status`,
    { token, signal },
  );
}

export function retryPaperIngestion(
  token: string,
  workspaceId: string,
  paperId: string,
): Promise<PaperResponse> {
  return requestJson<PaperResponse>(
    `/workspaces/${workspaceId}/papers/${paperId}/retry`,
    { method: "POST", token },
  );
}

export function deletePaper(
  token: string,
  workspaceId: string,
  paperId: string,
): Promise<void> {
  return requestJson<void>(`/workspaces/${workspaceId}/papers/${paperId}`, {
    method: "DELETE",
    token,
  });
}

export function uploadPaperWithProgress(
  token: string,
  workspaceId: string,
  params: {
    file: File;
    title?: string;
    onProgress?: (percent: number) => void;
  },
): Promise<PaperResponse> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const url = `${API_BASE_URL}/workspaces/${workspaceId}/papers`;
    xhr.open("POST", url, true);
    xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.setRequestHeader("Accept", "application/json");

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && params.onProgress) {
        const pct = Math.min(100, Math.round((event.loaded / event.total) * 100));
        params.onProgress(pct);
      }
    };

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as PaperResponse);
        } catch {
          reject(
            new ApiClientError("Invalid JSON response from upload endpoint.", {
              status: xhr.status,
              code: "invalid_response",
            }),
          );
        }
        return;
      }

      const error = buildErrorFromPayload(xhr.status, xhr.responseText || "");
      if (xhr.status === 401) {
        unauthorizedHandler?.();
      }
      reject(error);
    };

    xhr.onerror = () => {
      reject(
        new ApiClientError("Network error while uploading PDF.", {
          status: 0,
          code: "network_error",
        }),
      );
    };

    const formData = new FormData();
    formData.append("file", params.file);
    if (params.title && params.title.trim()) {
      formData.append("title", params.title.trim());
    }
    xhr.send(formData);
  });
}

// --- RAG Chat & Conversations ---
export function askResearchQuestion(
  token: string,
  workspaceId: string,
  payload: ChatAskRequest,
): Promise<ChatAskResponse> {
  return requestJson<ChatAskResponse>(`/workspaces/${workspaceId}/chat/ask`, {
    method: "POST",
    token,
    body: payload,
  });
}

export function listConversations(
  token: string,
  workspaceId: string,
  signal?: AbortSignal,
): Promise<ConversationSummaryResponse[]> {
  return requestJson<ConversationSummaryResponse[]>(
    `/workspaces/${workspaceId}/conversations`,
    { token, signal },
  );
}

export function getConversationDetail(
  token: string,
  workspaceId: string,
  conversationId: string,
  signal?: AbortSignal,
): Promise<ConversationDetailResponse> {
  return requestJson<ConversationDetailResponse>(
    `/workspaces/${workspaceId}/conversations/${conversationId}`,
    { token, signal },
  );
}

export function deleteConversation(
  token: string,
  workspaceId: string,
  conversationId: string,
): Promise<void> {
  return requestJson<void>(
    `/workspaces/${workspaceId}/conversations/${conversationId}`,
    { method: "DELETE", token },
  );
}

// --- Research Intelligence ---
export function comparePapers(
  token: string,
  workspaceId: string,
  payload: PaperCompareRequest,
): Promise<PaperComparisonResponse> {
  return requestJson<PaperComparisonResponse>(
    `/workspaces/${workspaceId}/research/compare`,
    { method: "POST", token, body: payload },
  );
}

export function discoverResearchGaps(
  token: string,
  workspaceId: string,
  payload: GapDiscoveryRequest,
): Promise<GapDiscoveryResponse> {
  return requestJson<GapDiscoveryResponse>(
    `/workspaces/${workspaceId}/research/gaps`,
    { method: "POST", token, body: payload },
  );
}

export function getPaperInsights(
  token: string,
  workspaceId: string,
  paperId: string,
  signal?: AbortSignal,
): Promise<PaperInsightResponse> {
  return requestJson<PaperInsightResponse>(
    `/workspaces/${workspaceId}/papers/${paperId}/insights`,
    { token, signal },
  );
}

export function generatePaperInsights(
  token: string,
  workspaceId: string,
  paperId: string,
  forceRefresh = false,
): Promise<PaperInsightResponse> {
  return requestJson<PaperInsightResponse>(
    `/workspaces/${workspaceId}/papers/${paperId}/insights`,
    { method: "POST", token, body: { force_refresh: forceRefresh } },
  );
}
