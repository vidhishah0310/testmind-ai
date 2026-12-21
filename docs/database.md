# TestMind AI — Database Schema & Indexes

Primary database: **MongoDB** (Atlas Free M0 recommended for seamless Home/Office sync, or local MongoDB 8.0), accessed asynchronously via `motor`.

## Phase 1 Collections

### `users`
| Field | Type | Notes |
| :--- | :--- | :--- |
| `_id` | `ObjectId` | Primary key |
| `email` | `string` | Lowercased, unique index `ux_users_email` |
| `full_name` | `string` | 2–120 chars |
| `password_hash` | `string` | `bcrypt` hash (never returned in API) |
| `role` | `string` | Default `"researcher"` |
| `is_active` | `bool` | Default `true` |
| `created_at` | `datetime (UTC)` | Immutable |
| `updated_at` | `datetime (UTC)` | Updated on profile change |

**Indexes:**
- `ux_users_email`: `{ email: 1 }` (unique)

### `projects`
| Field | Type | Notes |
| :--- | :--- | :--- |
| `_id` | `ObjectId` | Primary key |
| `owner_id` | `ObjectId` | References `users._id` |
| `name` | `string` | 2–120 chars |
| `name_normalized` | `string` | Lowercased trimmed name for duplicate check per owner |
| `description` | `string` | Optional, max 1000 chars |
| `language` | `string` | Default `"python"` |
| `latest_version_number` | `int` | Starts at `0`; incremented atomically in Phase 2+ |
| `run_count` | `int` | Starts at `0`; updated from real stored runs |
| `created_at` | `datetime (UTC)` | Immutable |
| `updated_at` | `datetime (UTC)` | Updated on rename/edit |

**Indexes:**
- `ix_projects_owner_updated`: `{ owner_id: 1, updated_at: -1 }`
- `ux_projects_owner_name`: `{ owner_id: 1, name_normalized: 1 }` (unique)

## Phase 2 Collections
- `source_versions` — immutable append-only snapshots (`owner_id`, `project_id`, `version_number` unique per project, `label`, `ingestion_method`, `content_sha256`, `skipped_files`, `files[]` with path/sha256/size/line_count/content).
  - *Trade-off:* Storing source snapshots inside MongoDB keeps Home/Office Atlas sync completely self-contained without local disk drift (enforced limit: 5 MB total per snapshot, well under MongoDB's 16 MB BSON limit; GridFS/object storage is the future scale-up path).
- `analysis_runs` — run lifecycle (`QUEUED → ANALYZING → COMPLETED/FAILED`), `tool_statuses[]`, `classes[]`, `imports[]`, `file_metrics[]`, and aggregated `summary` metrics.
- `functions` — extracted AST function/method records (`signature`, `parameters`, `return_annotation`, `decorators`, `docstring`, `start_line`, `end_line`, `loc`, `cyclomatic_complexity`, `max_nesting_depth`, `calls`).
- `static_findings` — deterministic static findings (`finding_id`, `file_path`, `line`, `severity`, `raw_severity`, `detection_source`, `rule_id`, `description`, `evidence`, `suggested_remediation`, `provenance: "STATIC_ANALYSIS"`).

## Planned Collections (Subsequent Phases)
- **Phase 3:** `generated_tests`
- **Phase 4:** `test_results`, `execution_logs`
- **Phase 5:** `mutation_results`, `defects`
- **Phase 7:** `patches`
- **Phase 8:** `experiments`, `experiment_metrics`
