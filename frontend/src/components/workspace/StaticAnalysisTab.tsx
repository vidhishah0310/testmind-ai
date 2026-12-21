import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  Info,
  Loader2,
  MinusCircle,
  Play,
  Search,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { api, ApiClientError } from "../../lib/api";
import type {
  AnalysisRunSummary,
  DetectionSource,
  SeverityLevel,
  SourceVersion,
  StaticFinding,
  ToolStatus,
} from "../../types/api";

interface StaticAnalysisTabProps {
  projectId: string;
  versions: SourceVersion[];
  runs: AnalysisRunSummary[];
  selectedRunId: string;
  onSelectRun: (runId: string) => void;
  onOpenInViewer: (versionId: string, filePath: string, line: number) => void;
}

const SEVERITY_BADGE: Record<SeverityLevel, string> = {
  CRITICAL: "border-rose-500/40 bg-rose-500/20 text-rose-300",
  HIGH: "border-rose-500/30 bg-rose-500/15 text-rose-300",
  MEDIUM: "border-amber-500/30 bg-amber-500/15 text-amber-300",
  LOW: "border-sky-500/30 bg-sky-500/15 text-sky-300",
};

function ToolStatusPill({ status }: { status: ToolStatus }) {
  const icon =
    status.status === "completed" ? (
      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
    ) : status.status === "unavailable" ? (
      <MinusCircle className="h-3.5 w-3.5 text-foreground-muted" />
    ) : (
      <XCircle className="h-3.5 w-3.5 text-rose-400" />
    );

  return (
    <div
      className="rounded-lg border border-border bg-surface p-3 text-xs"
      title={status.message ?? undefined}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 font-semibold uppercase tracking-wide text-foreground">
          {icon}
          {status.tool}
        </span>
        <span className="capitalize text-foreground-muted">{status.status}</span>
      </div>
      <p className="mt-1.5 font-mono text-[11px] text-foreground-muted">
        {status.status === "completed"
          ? `${status.finding_count} finding${status.finding_count === 1 ? "" : "s"} · ${status.duration_ms.toFixed(0)} ms${status.version ? ` · v${status.version}` : ""}`
          : status.message || "Unavailable"}
      </p>
    </div>
  );
}

export function StaticAnalysisTab({
  projectId,
  versions,
  runs,
  selectedRunId,
  onSelectRun,
  onOpenInViewer,
}: StaticAnalysisTabProps) {
  const queryClient = useQueryClient();
  const [sourceFilter, setSourceFilter] = useState<DetectionSource | "">("");
  const [severityFilter, setSeverityFilter] = useState<SeverityLevel | "">("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [selectedFinding, setSelectedFinding] = useState<StaticFinding | null>(null);
  const [targetVersionId, setTargetVersionId] = useState<string>("");
  const [runError, setRunError] = useState<string | null>(null);

  const activeRun = useMemo(
    () => runs.find((r) => r.id === selectedRunId) ?? runs[0],
    [runs, selectedRunId]
  );

  const analyzeMutation = useMutation({
    mutationFn: () =>
      api.analyzeProject(projectId, targetVersionId || activeRun?.source_version_id || undefined),
    onSuccess: (created) => {
      setRunError(null);
      queryClient.invalidateQueries({ queryKey: ["project-runs", projectId] });
      queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      onSelectRun(created.id);
      setPage(1);
      setSelectedFinding(null);
    },
    onError: (err) => {
      setRunError(err instanceof ApiClientError ? err.message : "Analysis failed.");
    },
  });

  const findingsQuery = useQuery({
    queryKey: ["run-findings", activeRun?.id, sourceFilter, severityFilter, search, page],
    queryFn: () =>
      api.getRunFindings(activeRun!.id, {
        detectionSource: sourceFilter,
        severity: severityFilter,
        search,
        page,
        pageSize: 25,
      }),
    enabled: Boolean(activeRun),
  });

  if (versions.length === 0) {
    return (
      <div className="card px-6 py-16 text-center">
        <ShieldAlert className="mx-auto h-8 w-8 text-foreground-muted" />
        <h2 className="mt-4 text-base font-semibold">Nothing to analyze yet</h2>
        <p className="mt-1.5 text-sm text-foreground-muted">
          Upload Python source code first to run AST parsing, Ruff linting, and Bandit security analysis.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Evidence provenance banner */}
      <div className="flex items-start gap-2.5 rounded-xl border border-accent/30 bg-accent-soft px-4 py-3 text-xs text-foreground">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
        <p className="leading-relaxed">
          All results below carry provenance{" "}
          <span className="rounded bg-surface-elevated px-1.5 py-0.5 font-mono text-[11px] font-semibold text-accent">
            STATIC_ANALYSIS
          </span>{" "}
          produced deterministically by AST, Ruff, Bandit, or optional Semgrep. They are strictly
          separated from confirmed execution failures (Phase 4) and AI-generated hypotheses (Phase 3+).
        </p>
      </div>

      {/* Controls bar */}
      <div className="card flex flex-col justify-between gap-3 p-4 lg:flex-row lg:items-center">
        <div className="flex flex-wrap items-center gap-3">
          {runs.length > 0 && (
            <>
              <label htmlFor="analysis-run-select" className="text-xs font-medium uppercase tracking-wider text-foreground-muted">
                Run
              </label>
              <select
                id="analysis-run-select"
                className="input-field w-auto min-w-[230px] py-1.5 text-xs"
                value={activeRun?.id ?? ""}
                onChange={(e) => {
                  onSelectRun(e.target.value);
                  setPage(1);
                  setSelectedFinding(null);
                }}
              >
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    v{r.version_number} · {r.state} · {r.summary.finding_count} findings (
                    {new Date(r.created_at).toLocaleString()})
                  </option>
                ))}
              </select>
            </>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select source version to analyze"
            className="input-field w-auto py-1.5 text-xs"
            value={targetVersionId || activeRun?.source_version_id || versions[0]?.id || ""}
            onChange={(e) => setTargetVersionId(e.target.value)}
          >
            {versions.map((v) => (
              <option key={v.id} value={v.id}>
                Target v{v.version_number}
              </option>
            ))}
          </select>
          <button
            type="button"
            className="btn-primary py-2 text-xs"
            disabled={analyzeMutation.isPending}
            onClick={() => analyzeMutation.mutate()}
          >
            {analyzeMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Play className="h-3.5 w-3.5" />
            )}
            {analyzeMutation.isPending ? "Analyzing…" : "Run Static Analysis"}
          </button>
        </div>
      </div>

      {runError && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {runError}
        </div>
      )}

      {!activeRun ? (
        <div className="card px-6 py-12 text-center text-sm text-foreground-muted">
          No analysis runs exist yet for this project. Click <strong>Run Static Analysis</strong> above.
        </div>
      ) : (
        <>
          {/* Real KPI strip */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div className="card p-4">
              <p className="text-[11px] uppercase tracking-wider text-foreground-muted">Files Parsed</p>
              <p className="mt-1.5 text-xl font-bold tabular-nums">
                {activeRun.summary.parsed_file_count}/{activeRun.summary.file_count}
              </p>
            </div>
            <div className="card p-4">
              <p className="text-[11px] uppercase tracking-wider text-foreground-muted">Total Lines</p>
              <p className="mt-1.5 text-xl font-bold tabular-nums">{activeRun.summary.total_lines}</p>
            </div>
            <div className="card p-4">
              <p className="text-[11px] uppercase tracking-wider text-foreground-muted">Functions / Classes</p>
              <p className="mt-1.5 text-xl font-bold tabular-nums">
                {activeRun.summary.function_count} / {activeRun.summary.class_count}
              </p>
            </div>
            <div className="card p-4">
              <p className="text-[11px] uppercase tracking-wider text-foreground-muted">Max Complexity</p>
              <p className="mt-1.5 text-xl font-bold tabular-nums">
                {activeRun.summary.max_cyclomatic_complexity}
              </p>
            </div>
            <div className="card p-4">
              <p className="text-[11px] uppercase tracking-wider text-foreground-muted">Static Findings</p>
              <p className="mt-1.5 text-xl font-bold tabular-nums">{activeRun.summary.finding_count}</p>
            </div>
          </div>

          {/* Tool status strip */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {activeRun.tool_statuses.map((st) => (
              <ToolStatusPill key={st.tool} status={st} />
            ))}
          </div>

          {/* Filters */}
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-foreground-muted" />
              <input
                type="search"
                className="input-field py-2 pl-9 text-xs"
                placeholder="Search finding description…"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
              />
            </div>

            <select
              aria-label="Filter by detection source"
              className="input-field w-auto py-2 text-xs"
              value={sourceFilter}
              onChange={(e) => {
                setSourceFilter(e.target.value as DetectionSource | "");
                setPage(1);
              }}
            >
              <option value="">All sources</option>
              <option value="ast">AST</option>
              <option value="ruff">Ruff</option>
              <option value="bandit">Bandit</option>
              <option value="semgrep">Semgrep</option>
            </select>

            <select
              aria-label="Filter by severity"
              className="input-field w-auto py-2 text-xs"
              value={severityFilter}
              onChange={(e) => {
                setSeverityFilter(e.target.value as SeverityLevel | "");
                setPage(1);
              }}
            >
              <option value="">All severities</option>
              <option value="HIGH">HIGH</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="LOW">LOW</option>
            </select>
          </div>

          {/* Findings table + detail panel */}
          <div className="grid gap-4 lg:grid-cols-12">
            <div className={`card overflow-hidden ${selectedFinding ? "lg:col-span-8" : "lg:col-span-12"}`}>
              {findingsQuery.isLoading ? (
                <div className="flex items-center justify-center py-14 text-sm text-foreground-muted">
                  <Loader2 className="mr-2 h-4 w-4 animate-spin text-accent" />
                  Loading static findings…
                </div>
              ) : findingsQuery.isError ? (
                <div className="flex items-center justify-center gap-2 py-14 text-sm text-rose-300">
                  <AlertCircle className="h-4 w-4" />
                  Failed to load findings.
                </div>
              ) : (findingsQuery.data?.items.length ?? 0) === 0 ? (
                <div className="py-14 text-center text-sm text-foreground-muted">
                  {sourceFilter || severityFilter || search.trim()
                    ? "No findings match the current filters."
                    : "No static-analysis findings were reported for this snapshot."}
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-border bg-surface-muted/40 text-[11px] uppercase tracking-wider text-foreground-muted">
                      <tr>
                        <th className="px-4 py-3">Severity</th>
                        <th className="px-4 py-3">Source / Rule</th>
                        <th className="px-4 py-3">Location</th>
                        <th className="px-4 py-3">Description</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {findingsQuery.data!.items.map((item) => (
                        <tr
                          key={item.id}
                          onClick={() => setSelectedFinding(item)}
                          className={`cursor-pointer transition hover:bg-surface-muted/40 ${
                            selectedFinding?.id === item.id ? "bg-accent-soft/40" : ""
                          }`}
                        >
                          <td className="whitespace-nowrap px-4 py-3">
                            <span
                              className={`inline-flex rounded border px-2 py-0.5 text-[10px] font-semibold ${SEVERITY_BADGE[item.severity]}`}
                            >
                              {item.severity}
                            </span>
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 font-mono text-[11px]">
                            <span className="uppercase text-foreground-muted">
                              {item.detection_source}
                            </span>{" "}
                            · <span className="text-foreground">{item.rule_id}</span>
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 font-mono text-[11px] text-foreground-muted">
                            {item.file_path}:{item.line}
                          </td>
                          <td className="max-w-md truncate px-4 py-3 text-foreground">
                            {item.description}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {findingsQuery.data && findingsQuery.data.meta.total_pages > 1 && (
                <div className="flex items-center justify-between border-t border-border px-4 py-3 text-xs text-foreground-muted">
                  <span>
                    Page {findingsQuery.data.meta.page} of {findingsQuery.data.meta.total_pages} (
                    {findingsQuery.data.meta.total} findings)
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      className="btn-secondary py-1 text-xs"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => p - 1)}
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      className="btn-secondary py-1 text-xs"
                      disabled={page >= findingsQuery.data.meta.total_pages}
                      onClick={() => setPage((p) => p + 1)}
                    >
                      Next
                    </button>
                  </div>
                </div>
              )}
            </div>

            {selectedFinding && (
              <div className="card space-y-4 p-5 lg:col-span-4">
                <div className="flex items-start justify-between gap-2">
                  <span
                    className={`inline-flex rounded border px-2 py-0.5 text-[10px] font-semibold ${SEVERITY_BADGE[selectedFinding.severity]}`}
                  >
                    {selectedFinding.severity}
                  </span>
                  <span className="rounded border border-accent/30 bg-accent-soft px-2 py-0.5 font-mono text-[10px] text-accent">
                    {selectedFinding.provenance}
                  </span>
                </div>

                <div>
                  <p className="text-[11px] uppercase tracking-wider text-foreground-muted">Finding ID</p>
                  <p className="mt-1 break-all font-mono text-[11px] text-foreground">
                    {selectedFinding.finding_id}
                  </p>
                </div>

                <div>
                  <p className="text-[11px] uppercase tracking-wider text-foreground-muted">Description</p>
                  <p className="mt-1 text-xs leading-relaxed text-foreground">
                    {selectedFinding.description}
                  </p>
                </div>

                {selectedFinding.evidence && (
                  <div>
                    <p className="text-[11px] uppercase tracking-wider text-foreground-muted">Evidence</p>
                    <pre className="mt-1 overflow-x-auto rounded-lg border border-border bg-surface p-2.5 font-mono text-[11px] text-foreground">
                      {selectedFinding.evidence}
                    </pre>
                  </div>
                )}

                <div>
                  <p className="text-[11px] uppercase tracking-wider text-foreground-muted">
                    Suggested Remediation
                  </p>
                  <p className="mt-1 text-xs leading-relaxed text-foreground-muted">
                    {selectedFinding.suggested_remediation || "No automatic remediation hint provided."}
                  </p>
                </div>

                <div className="border-t border-border pt-3">
                  <button
                    type="button"
                    className="btn-secondary w-full py-2 text-xs"
                    onClick={() =>
                      onOpenInViewer(
                        activeRun.source_version_id,
                        selectedFinding.file_path,
                        selectedFinding.line
                      )
                    }
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                    Open {selectedFinding.file_path}:{selectedFinding.line} in Viewer
                  </button>
                </div>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
