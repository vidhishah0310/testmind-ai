export interface ApiErrorDetail {
  code: string;
  message: string;
  correlation_id?: string;
  details?: Array<{ field: string; message: string }>;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in_seconds: number;
  user: User;
}

export interface Project {
  id: string;
  owner_id: string;
  name: string;
  description: string;
  language: "python";
  latest_version_number: number;
  run_count: number;
  created_at: string;
  updated_at: string;
}

export interface PaginationMeta {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface ProjectListResponse {
  items: Project[];
  meta: PaginationMeta;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  app: string;
  environment: string;
  database: "connected" | "disconnected";
  timestamp: string;
}

// --- Phase 2: Source Ingestion & Static Analysis ---

export type IngestionMethod = "file_upload" | "zip_upload" | "paste";
export type SeverityLevel = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
export type DetectionSource = "ast" | "ruff" | "bandit" | "semgrep";
export type ToolStatusValue = "completed" | "unavailable" | "failed" | "timed_out";

export interface SourceFileManifest {
  path: string;
  sha256: string;
  size_bytes: number;
  line_count: number;
}

export interface SourceVersion {
  id: string;
  project_id: string;
  version_number: number;
  label: string;
  ingestion_method: IngestionMethod;
  content_sha256: string;
  file_count: number;
  total_bytes: number;
  skipped_files: string[];
  files: SourceFileManifest[];
  created_at: string;
}

export interface SourceFileContent {
  source_version_id: string;
  version_number: number;
  path: string;
  sha256: string;
  size_bytes: number;
  line_count: number;
  content: string;
}

export interface ToolStatus {
  tool: DetectionSource;
  status: ToolStatusValue;
  version: string | null;
  duration_ms: number;
  finding_count: number;
  message: string | null;
}

export interface AnalysisSummaryMetrics {
  file_count: number;
  parsed_file_count: number;
  syntax_error_count: number;
  total_lines: number;
  non_empty_lines: number;
  comment_lines: number;
  function_count: number;
  class_count: number;
  import_count: number;
  local_dependency_count: number;
  max_cyclomatic_complexity: number;
  avg_cyclomatic_complexity: number;
  finding_count: number;
  findings_by_severity: Record<string, number>;
  findings_by_source: Record<string, number>;
}

export interface AnalysisRunSummary {
  id: string;
  project_id: string;
  source_version_id: string;
  version_number: number;
  state: string;
  stage: string;
  progress_percent: number;
  tool_statuses: ToolStatus[];
  summary: AnalysisSummaryMetrics;
  error_message: string | null;
  started_at: string;
  completed_at: string | null;
  duration_ms: number;
  created_at: string;
}

export interface SourceIngestionResponse {
  source_version: SourceVersion;
  analysis_run: AnalysisRunSummary | null;
}

export interface ParameterInfo {
  name: string;
  kind: string;
  annotation: string | null;
  has_default: boolean;
}

export interface FunctionSymbol {
  id: string;
  file_path: string;
  name: string;
  qualified_name: string;
  kind: "function" | "async_function" | "method" | "async_method";
  class_name: string | null;
  signature: string;
  parameters: ParameterInfo[];
  return_annotation: string | null;
  decorators: string[];
  docstring: string | null;
  start_line: number;
  end_line: number;
  loc: number;
  cyclomatic_complexity: number;
  max_nesting_depth: number;
  calls: string[];
}

export interface ClassSymbol {
  file_path: string;
  name: string;
  bases: string[];
  docstring: string | null;
  start_line: number;
  end_line: number;
  method_names: string[];
}

export interface ImportSymbol {
  file_path: string;
  module: string | null;
  names: string[];
  level: number;
  line: number;
  is_local_dependency: boolean;
  resolved_path: string | null;
}

export interface FileMetrics {
  file_path: string;
  language: string;
  parse_ok: boolean;
  syntax_error: string | null;
  metrics: Record<string, number>;
}

export interface RunSymbolsResponse {
  analysis_run_id: string;
  source_version_id: string;
  functions: FunctionSymbol[];
  classes: ClassSymbol[];
  imports: ImportSymbol[];
  files: FileMetrics[];
}

export interface StaticFinding {
  id: string;
  finding_id: string;
  file_path: string;
  line: number;
  column: number | null;
  end_line: number | null;
  severity: SeverityLevel;
  raw_severity: string;
  detection_source: DetectionSource;
  rule_id: string;
  description: string;
  evidence: string;
  suggested_remediation: string;
  provenance: "STATIC_ANALYSIS";
}

export interface StaticFindingsListResponse {
  items: StaticFinding[];
  meta: PaginationMeta;
}

// --- Phase 3: AI Test Generation & Validation ---

export type AIProviderName = "openai" | "gemini";
export type TestApprovalStatus = "PENDING" | "APPROVED" | "REJECTED";
export type TestValidationStatus = "VALID" | "VALID_WITH_WARNINGS" | "INVALID";

export type TestCategory =
  | "happy_path"
  | "boundary"
  | "edge_case"
  | "invalid_input"
  | "exception_handling"
  | "null_empty"
  | "state_transition"
  | "security_negative"
  | "regression"
  | "integration_mocked";

export interface ProviderInfo {
  name: AIProviderName;
  display_name: string;
  configured: boolean;
  available: boolean;
  default_model: string;
  reason: string | null;
}

export interface ProvidersListResponse {
  default_provider: string | null;
  providers: ProviderInfo[];
  categories: TestCategory[];
  category_descriptions: Record<string, string>;
}

export interface GenerateTestsRequest {
  provider?: AIProviderName;
  model?: string;
  source_version_id?: string;
  file_paths?: string[];
  symbol_ids?: string[];
  categories: TestCategory[];
  max_tests: number;
  behavioral_spec?: string;
  additional_context?: string;
}

export interface GeneratedTestItem {
  id: string;
  generation_run_id: string;
  project_id: string;
  source_version_id: string;
  name: string;
  category: TestCategory;
  original_category: string;
  target_file: string;
  target_symbol: string;
  description: string;
  assertions_summary: string;
  confidence_note: string;
  code: string;
  syntax_valid: boolean;
  has_assertions: boolean;
  assertion_count: number;
  safety_warnings: string[];
  validation_issues: string[];
  validation_status: TestValidationStatus;
  approval_status: TestApprovalStatus;
  provenance: "AI_GENERATED";
  approved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface TestValidationSummary {
  total_candidates: number;
  valid_count: number;
  warning_count: number;
  invalid_count: number;
  has_assertion_count: number;
  safety_warning_count: number;
  approved_count: number;
  rejected_count: number;
  pending_count: number;
  parse_repair_applied: boolean;
  assembled_syntax_valid: boolean;
  assembled_syntax_error: string | null;
  raw_parse_error: string | null;
}

export interface LLMUsage {
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  estimated_cost_usd: number | null;
}

export interface TestGenerationRunSummary {
  id: string;
  project_id: string;
  source_version_id: string;
  version_number: number;
  provider: string;
  model: string;
  status: "COMPLETED" | "FAILED";
  provenance: "AI_GENERATED";
  target_files: string[];
  target_symbols: string[];
  categories: string[];
  max_tests: number;
  behavioral_spec_present: boolean;
  spec_sha256: string | null;
  prompt_sha256: string;
  prompt_injection_flags: string[];
  summary: string;
  usage: LLMUsage;
  latency_ms: number;
  retry_count: number;
  finish_reason: string | null;
  validation_summary: TestValidationSummary;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface TestGenerationRunDetail extends TestGenerationRunSummary {
  behavioral_spec: string;
  imports: string[];
  import_warnings: string[];
  fixtures: string;
  fixtures_valid: boolean;
  fixtures_warnings: string[];
  assembled_code: string;
  approved_assembled_code: string;
  approved_assembled_syntax_valid: boolean;
  tests: GeneratedTestItem[];
}

export interface UpdateTestApprovalResponse {
  test: GeneratedTestItem;
  approved_count: number;
  rejected_count: number;
  pending_count: number;
  approved_assembled_code: string;
  approved_assembled_syntax_valid: boolean;
}
