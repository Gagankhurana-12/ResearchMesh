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

// --- Auth ---
export interface RegisterRequest {
  email: string;
  full_name: string;
  password: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface UserResponse {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: UserResponse;
}

// --- Workspaces ---
export interface WorkspaceCreateRequest {
  name: string;
  description?: string | null;
}

export interface WorkspaceUpdateRequest {
  name?: string | null;
  description?: string | null;
}

export interface WorkspaceResponse {
  id: string;
  name: string;
  description: string | null;
  owner_id: string;
  role: string | null;
  created_at: string;
  updated_at: string;
}

// --- Papers & Ingestion ---
export type PaperStatus = "uploaded" | "processing" | "completed" | "failed";

export interface DocumentChunkResponse {
  id: string;
  paper_id: string;
  page_number: number;
  chunk_index: number;
  content: string;
  token_count: number | null;
  qdrant_point_id: string | null;
  created_at: string;
}

export interface PaperResponse {
  id: string;
  workspace_id: string;
  uploaded_by_id: string | null;
  title: string;
  authors: string[] | null;
  publication_year: number | null;
  abstract: string | null;
  filename: string;
  storage_backend: string;
  file_size_bytes: number | null;
  page_count: number | null;
  chunk_count: number;
  status: PaperStatus;
  error_message: string | null;
  processed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PaperDetailResponse extends PaperResponse {
  chunks: DocumentChunkResponse[];
}

export interface PaperStatusResponse {
  id: string;
  workspace_id: string;
  status: PaperStatus;
  page_count: number | null;
  chunk_count: number;
  error_message: string | null;
  processed_at: string | null;
  updated_at: string;
}

// --- RAG Chat & Citations ---
export type ConfidenceLevel = "high" | "medium" | "low";

export interface CitationItem {
  source_tag: string;
  chunk_id: string;
  paper_id: string;
  paper_title: string;
  page_number: number;
  supporting_excerpt: string;
  similarity_score: number;
}

export interface PaperUsed {
  paper_id: string;
  title: string;
  authors: string[] | null;
  pages_cited: number[];
}

export interface ChatAskRequest {
  question: string;
  conversation_id?: string | null;
  paper_ids?: string[] | null;
  top_k?: number | null;
}

export interface ChatAskResponse {
  conversation_id: string;
  message_id: string;
  answer: string;
  citations: CitationItem[];
  papers_used: PaperUsed[];
  confidence: ConfidenceLevel;
  evidence_assessment: string;
  insufficient_evidence: boolean;
  created_at: string;
}

export interface MessageResponse {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  citations: CitationItem[] | null;
  papers_used: PaperUsed[] | null;
  confidence: ConfidenceLevel | null;
  evidence_assessment: string | null;
  insufficient_evidence: boolean | null;
  created_at: string;
}

export interface ConversationSummaryResponse {
  id: string;
  workspace_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetailResponse extends ConversationSummaryResponse {
  messages: MessageResponse[];
}

// --- Research Intelligence ---
export interface CitedSection {
  summary: string;
  citations: CitationItem[];
  insufficient_evidence: boolean;
}

export interface PaperCompareRequest {
  paper_ids: string[];
  focus?: string | null;
}

export interface PaperComparisonMatrixEntry {
  paper_id: string;
  paper_title: string;
  authors: string[] | null;
  research_objectives: CitedSection;
  methodologies: CitedSection;
  datasets: CitedSection;
  findings: CitedSection;
  limitations: CitedSection;
}

export interface ComparativePoint {
  point: string;
  citations: CitationItem[];
}

export interface PaperComparisonResponse {
  analysis_id: string;
  workspace_id: string;
  papers: PaperComparisonMatrixEntry[];
  similarities: ComparativePoint[];
  differences: ComparativePoint[];
  citations: CitationItem[];
  insufficient_evidence: boolean;
  evidence_assessment: string;
  created_at: string;
}

export interface GapDiscoveryRequest {
  paper_ids?: string[] | null;
  focus?: string | null;
}

export interface EvidenceObservation {
  kind: "extracted_evidence";
  statement: string;
  citations: CitationItem[];
}

export interface ResearchHypothesis {
  kind: "ai_generated_hypothesis";
  hypothesis: string;
  rationale: string;
  supporting_evidence_citations: CitationItem[];
  scope_note: string;
}

export interface ExtractedEvidenceSection {
  repeatedly_studied_areas: EvidenceObservation[];
  methodological_limitations: EvidenceObservation[];
  conflicting_findings: EvidenceObservation[];
}

export interface AIHypothesesSection {
  underexplored_topics: ResearchHypothesis[];
  potential_future_directions: ResearchHypothesis[];
}

export interface GapDiscoveryResponse {
  analysis_id: string;
  workspace_id: string;
  paper_ids_analyzed: string[];
  collection_scope_notice: string;
  extracted_evidence: ExtractedEvidenceSection;
  ai_hypotheses: AIHypothesesSection;
  citations: CitationItem[];
  insufficient_evidence: boolean;
  evidence_assessment: string;
  created_at: string;
}

export interface PaperInsightResponse {
  id: string;
  paper_id: string;
  workspace_id: string;
  paper_title: string;
  authors: string[] | null;
  research_problem: CitedSection;
  objectives: CitedSection;
  methodology: CitedSection;
  key_findings: CitedSection;
  limitations: CitedSection;
  future_work: CitedSection;
  citations: CitationItem[];
  insufficient_evidence: boolean;
  model_name: string | null;
  created_at: string;
  updated_at: string;
}
