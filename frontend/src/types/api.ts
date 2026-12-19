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
