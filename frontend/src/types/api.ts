export type DatabaseStatus = "connected" | "not_configured" | "unavailable";

export interface DatabaseHealth {
  status: DatabaseStatus;
  connected: boolean;
  latency_ms: number | null;
  message: string;
}

export interface HealthResponse {
  status: "healthy" | "degraded";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  database: DatabaseHealth;
}

export interface ApiErrorDetail {
  code: string;
  message: string;
  details?: unknown;
  request_id?: string | null;
}

export interface ApiErrorResponse {
  error: ApiErrorDetail;
}

export type WorkspaceSection = "library" | "chat" | "compare" | "citations";
