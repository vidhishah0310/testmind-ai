import type {
  AnalysisRunSummary,
  ApiErrorDetail,
  AuthTokenResponse,
  DetectionSource,
  GenerateTestsRequest,
  HealthResponse,
  Project,
  ProjectListResponse,
  ProvidersListResponse,
  RunSymbolsResponse,
  SeverityLevel,
  SourceFileContent,
  SourceIngestionResponse,
  SourceVersion,
  StaticFindingsListResponse,
  TestApprovalStatus,
  TestGenerationRunDetail,
  TestGenerationRunSummary,
  UpdateTestApprovalResponse,
  User,
} from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "/api/v1";
export const TOKEN_STORAGE_KEY = "testmind_access_token";

export class ApiClientError extends Error {
  public readonly status: number;
  public readonly code: string;
  public readonly correlationId?: string;
  public readonly details?: Array<{ field: string; message: string }>;

  constructor(status: number, error: ApiErrorDetail) {
    super(error.message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = error.code;
    this.correlationId = error.correlation_id;
    this.details = error.details;
  }
}

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  const isFormData = init.body instanceof FormData;
  if (init.body && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  } catch {
    throw new ApiClientError(0, {
      code: "NETWORK_ERROR",
      message: "Unable to reach the TestMind AI API server. Check that the backend is running.",
    });
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get("content-type") ?? "";
  const isJson = contentType.includes("application/json");
  const payload = isJson ? await response.json() : null;

  if (!response.ok) {
    const apiErr: ApiErrorDetail = payload?.error ?? {
      code: `HTTP_${response.status}`,
      message: `Request failed with status ${response.status}.`,
      correlation_id: response.headers.get("X-Correlation-ID") ?? undefined,
    };
    throw new ApiClientError(response.status, apiErr);
  }

  return payload as T;
}

export const api = {
  health: () => request<HealthResponse>("/health"),

  register: (data: { email: string; full_name: string; password: string }) =>
    request<AuthTokenResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  login: (data: { email: string; password: string }) =>
    request<AuthTokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  me: () => request<User>("/auth/me"),

  listProjects: (params: { search?: string; page?: number; pageSize?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.search?.trim()) qs.set("search", params.search.trim());
    if (params.page) qs.set("page", String(params.page));
    if (params.pageSize) qs.set("page_size", String(params.pageSize));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<ProjectListResponse>(`/projects${suffix}`);
  },

  getProject: (projectId: string) => request<Project>(`/projects/${projectId}`),

  createProject: (data: { name: string; description: string }) =>
    request<Project>("/projects", {
      method: "POST",
      body: JSON.stringify({ ...data, language: "python" }),
    }),

  updateProject: (projectId: string, data: { name?: string; description?: string }) =>
    request<Project>(`/projects/${projectId}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  deleteProject: (projectId: string) =>
    request<void>(`/projects/${projectId}`, {
      method: "DELETE",
    }),

  // --- Phase 2: Source Ingestion & Static Analysis ---

  uploadSource: (
    projectId: string,
    files: File[],
    options: { label?: string; autoAnalyze?: boolean } = {}
  ) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    form.append("label", options.label ?? "");
    form.append("auto_analyze", String(options.autoAnalyze ?? true));
    return request<SourceIngestionResponse>(`/projects/${projectId}/upload`, {
      method: "POST",
      body: form,
    });
  },

  pasteSource: (
    projectId: string,
    data: { filename: string; content: string; label?: string; auto_analyze?: boolean }
  ) =>
    request<SourceIngestionResponse>(`/projects/${projectId}/source/paste`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  listVersions: (projectId: string) =>
    request<SourceVersion[]>(`/projects/${projectId}/versions`),

  getVersionFile: (projectId: string, versionId: string, path: string) => {
    const qs = new URLSearchParams({ path });
    return request<SourceFileContent>(
      `/projects/${projectId}/versions/${versionId}/file?${qs.toString()}`
    );
  },

  analyzeProject: (projectId: string, sourceVersionId?: string) =>
    request<AnalysisRunSummary>(`/projects/${projectId}/analyze`, {
      method: "POST",
      body: JSON.stringify({ source_version_id: sourceVersionId ?? null }),
    }),

  listProjectRuns: (projectId: string) =>
    request<AnalysisRunSummary[]>(`/projects/${projectId}/runs`),

  getRunSymbols: (runId: string, params: { filePath?: string; search?: string } = {}) => {
    const qs = new URLSearchParams();
    if (params.filePath) qs.set("file_path", params.filePath);
    if (params.search?.trim()) qs.set("search", params.search.trim());
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<RunSymbolsResponse>(`/runs/${runId}/symbols${suffix}`);
  },

  getRunFindings: (
    runId: string,
    params: {
      detectionSource?: DetectionSource | "";
      severity?: SeverityLevel | "";
      filePath?: string;
      search?: string;
      page?: number;
      pageSize?: number;
    } = {}
  ) => {
    const qs = new URLSearchParams();
    if (params.detectionSource) qs.set("detection_source", params.detectionSource);
    if (params.severity) qs.set("severity", params.severity);
    if (params.filePath) qs.set("file_path", params.filePath);
    if (params.search?.trim()) qs.set("search", params.search.trim());
    if (params.page) qs.set("page", String(params.page));
    if (params.pageSize) qs.set("page_size", String(params.pageSize));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<StaticFindingsListResponse>(`/runs/${runId}/findings${suffix}`);
  },

  // --- Phase 3: AI Test Generation & Validation ---

  listAIProviders: () => request<ProvidersListResponse>("/ai/providers"),

  generateTests: (projectId: string, payload: GenerateTestsRequest) =>
    request<TestGenerationRunDetail>(`/projects/${projectId}/tests/generate`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listTestGenerationRuns: (projectId: string) =>
    request<TestGenerationRunSummary[]>(`/projects/${projectId}/test-runs`),

  getTestGenerationRun: (runId: string) =>
    request<TestGenerationRunDetail>(`/test-runs/${runId}`),

  updateTestApproval: (testId: string, approvalStatus: TestApprovalStatus) =>
    request<UpdateTestApprovalResponse>(`/generated-tests/${testId}/approval`, {
      method: "PATCH",
      body: JSON.stringify({ approval_status: approvalStatus }),
    }),
};
