import { useEffect, useMemo, useState } from "react";
import Editor from "@monaco-editor/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Download,
  Info,
  Loader2,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  X,
  XCircle,
} from "lucide-react";
import { useTheme } from "../../context/ThemeContext";
import { api, ApiClientError } from "../../lib/api";
import type {
  AIProviderName,
  AnalysisRunSummary,
  GeneratedTestItem,
  SourceVersion,
  TestApprovalStatus,
  TestCategory,
  TestValidationStatus,
} from "../../types/api";

interface TestGenerationTabProps {
  projectId: string;
  versions: SourceVersion[];
  runs: AnalysisRunSummary[];
}

const DEFAULT_CATEGORIES: TestCategory[] = [
  "happy_path",
  "boundary",
  "edge_case",
  "invalid_input",
  "exception_handling",
];

const CATEGORY_LABELS: Record<TestCategory, string> = {
  happy_path: "Happy Path",
  boundary: "Boundary",
  edge_case: "Edge Case",
  invalid_input: "Invalid Input",
  exception_handling: "Exceptions",
  null_empty: "Null / Empty",
  state_transition: "State Transition",
  security_negative: "Security Negative",
  regression: "Regression",
  integration_mocked: "Mocked Integration",
};

const VALIDATION_BADGE: Record<TestValidationStatus, string> = {
  VALID: "border-emerald-500/30 bg-emerald-500/15 text-emerald-300",
  VALID_WITH_WARNINGS: "border-amber-500/30 bg-amber-500/15 text-amber-300",
  INVALID: "border-rose-500/30 bg-rose-500/15 text-rose-300",
};

const APPROVAL_BADGE: Record<TestApprovalStatus, string> = {
  APPROVED: "border-emerald-500/40 bg-emerald-500/20 text-emerald-300",
  REJECTED: "border-rose-500/40 bg-rose-500/20 text-rose-300",
  PENDING: "border-border bg-surface-muted text-foreground-muted",
};

function formatCost(cost: number | null): string {
  if (cost === null || cost === undefined) return "N/A";
  if (cost < 0.0001) return "< $0.0001";
  return `$${cost.toFixed(4)}`;
}

export function TestGenerationTab({ projectId, versions, runs }: TestGenerationTabProps) {
  const { theme } = useTheme();
  const queryClient = useQueryClient();

  const [selectedProvider, setSelectedProvider] = useState<AIProviderName | "">("");
  const [modelOverride, setModelOverride] = useState("");
  const [targetVersionId, setTargetVersionId] = useState("");
  const [selectedFiles, setSelectedFiles] = useState<string[]>([]);
  const [selectedSymbolIds, setSelectedSymbolIds] = useState<string[]>([]);
  const [categories, setCategories] = useState<TestCategory[]>(DEFAULT_CATEGORIES);
  const [maxTests, setMaxTests] = useState(12);
  const [behavioralSpec, setBehavioralSpec] = useState("");
  const [selectedGenRunId, setSelectedGenRunId] = useState("");
  const [suiteMode, setSuiteMode] = useState<"all" | "approved">("all");
  const [expandedTestId, setExpandedTestId] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [genError, setGenError] = useState<string | null>(null);

  const providersQuery = useQuery({
    queryKey: ["ai-providers"],
    queryFn: api.listAIProviders,
  });

  const testRunsQuery = useQuery({
    queryKey: ["project-test-runs", projectId],
    queryFn: () => api.listTestGenerationRuns(projectId),
    enabled: Boolean(projectId),
  });

  const providers = providersQuery.data?.providers ?? [];
  const allCategories = providersQuery.data?.categories ?? (Object.keys(CATEGORY_LABELS) as TestCategory[]);
  const categoryDescriptions = providersQuery.data?.category_descriptions ?? {};

  const activeProviderName = useMemo<AIProviderName | "">(() => {
    if (selectedProvider) return selectedProvider;
    return (providersQuery.data?.default_provider as AIProviderName | null) ?? providers[0]?.name ?? "";
  }, [selectedProvider, providersQuery.data?.default_provider, providers]);

  const activeProviderInfo = useMemo(
    () => providers.find((p) => p.name === activeProviderName),
    [providers, activeProviderName]
  );

  const activeVersion = useMemo(
    () => versions.find((v) => v.id === targetVersionId) ?? versions[0],
    [versions, targetVersionId]
  );

  useEffect(() => {
    if (!activeVersion) return;
    setSelectedFiles((prev) => {
      const valid = prev.filter((p) => activeVersion.files.some((f) => f.path === p));
      if (valid.length > 0) return valid;
      return activeVersion.files.map((f) => f.path);
    });
    setSelectedSymbolIds([]);
  }, [activeVersion]);

  const matchingAnalysisRun = useMemo(() => {
    if (!activeVersion) return undefined;
    return runs.find((r) => r.source_version_id === activeVersion.id && r.state === "COMPLETED");
  }, [runs, activeVersion]);

  const symbolsQuery = useQuery({
    queryKey: ["run-symbols-for-gen", matchingAnalysisRun?.id],
    queryFn: () => api.getRunSymbols(matchingAnalysisRun!.id),
    enabled: Boolean(matchingAnalysisRun),
  });

  const availableSymbols = useMemo(() => {
    const funcs = symbolsQuery.data?.functions ?? [];
    if (selectedFiles.length === 0) return funcs;
    return funcs.filter((f) => selectedFiles.includes(f.file_path));
  }, [symbolsQuery.data?.functions, selectedFiles]);

  const testRuns = testRunsQuery.data ?? [];
  const activeGenRunSummary = useMemo(
    () => testRuns.find((r) => r.id === selectedGenRunId) ?? testRuns[0],
    [testRuns, selectedGenRunId]
  );

  const runDetailQuery = useQuery({
    queryKey: ["test-run-detail", activeGenRunSummary?.id],
    queryFn: () => api.getTestGenerationRun(activeGenRunSummary!.id),
    enabled: Boolean(activeGenRunSummary),
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      api.generateTests(projectId, {
        provider: activeProviderName || undefined,
        model: modelOverride.trim() || undefined,
        source_version_id: activeVersion?.id,
        file_paths: selectedFiles,
        symbol_ids: selectedSymbolIds,
        categories,
        max_tests: maxTests,
        behavioral_spec: behavioralSpec.trim() || undefined,
      }),
    onSuccess: (created) => {
      setGenError(null);
      queryClient.setQueryData(["test-run-detail", created.id], created);
      queryClient.invalidateQueries({ queryKey: ["project-test-runs", projectId] });
      setSelectedGenRunId(created.id);
      setSuiteMode("all");
      setExpandedTestId(created.tests[0]?.id ?? null);
    },
    onError: (err) => {
      queryClient.invalidateQueries({ queryKey: ["project-test-runs", projectId] });
      setGenError(err instanceof ApiClientError ? err.message : "Test generation failed.");
    },
  });

  const approvalMutation = useMutation({
    mutationFn: ({ testId, status }: { testId: string; status: TestApprovalStatus }) =>
      api.updateTestApproval(testId, status),
    onSuccess: (res, vars) => {
      const runId = activeGenRunSummary?.id;
      if (runId) {
        queryClient.setQueryData(["test-run-detail", runId], (old: typeof runDetailQuery.data) => {
          if (!old) return old;
          return {
            ...old,
            approved_assembled_code: res.approved_assembled_code,
            approved_assembled_syntax_valid: res.approved_assembled_syntax_valid,
            validation_summary: {
              ...old.validation_summary,
              approved_count: res.approved_count,
              rejected_count: res.rejected_count,
              pending_count: res.pending_count,
            },
            tests: old.tests.map((t) => (t.id === vars.testId ? res.test : t)),
          };
        });
      }
      queryClient.invalidateQueries({ queryKey: ["project-test-runs", projectId] });
    },
  });

  const toggleCategory = (cat: TestCategory) => {
    setCategories((prev) =>
      prev.includes(cat) ? (prev.length > 1 ? prev.filter((c) => c !== cat) : prev) : [...prev, cat]
    );
  };

  const toggleFile = (path: string) => {
    setSelectedFiles((prev) =>
      prev.includes(path) ? prev.filter((p) => p !== path) : [...prev, path]
    );
  };

  const toggleSymbol = (symbolId: string) => {
    setSelectedSymbolIds((prev) =>
      prev.includes(symbolId) ? prev.filter((id) => id !== symbolId) : [...prev, symbolId]
    );
  };

  const detail = runDetailQuery.data;
  const displayedCode =
    suiteMode === "approved" ? detail?.approved_assembled_code ?? "" : detail?.assembled_code ?? "";

  const handleCopy = async () => {
    if (!displayedCode) return;
    try {
      await navigator.clipboard.writeText(displayedCode);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard errors
    }
  };

  const handleDownload = () => {
    if (!displayedCode || !detail) return;
    const blob = new Blob([displayedCode], { type: "text/x-python;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `test_generated_v${detail.version_number}_${suiteMode}.py`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  if (versions.length === 0) {
    return (
      <div className="card px-6 py-16 text-center">
        <Sparkles className="mx-auto h-8 w-8 text-foreground-muted" />
        <h2 className="mt-4 text-base font-semibold">No source snapshots available</h2>
        <p className="mt-1.5 text-sm text-foreground-muted">
          Upload Python source code first to generate validated pytest candidates.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Strict provenance banner */}
      <div className="flex items-start gap-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-foreground">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
        <p className="leading-relaxed">
          Every test below carries provenance{" "}
          <span className="rounded bg-surface-elevated px-1.5 py-0.5 font-mono text-[11px] font-semibold text-amber-300">
            AI_GENERATED
          </span>{" "}
          and is validated statically via Python AST only — <strong>never executed</strong> inside the
          API server. Do not treat generated candidates or hypotheses as confirmed defects until
          isolated execution in Phase 4.
        </p>
      </div>

      {/* Generation Configuration Card */}
      <div className="card space-y-5 p-5">
        <div className="flex flex-col justify-between gap-3 md:flex-row md:items-center">
          <div>
            <h2 className="text-base font-semibold">AI Test Generation Studio</h2>
            <p className="mt-0.5 text-xs text-foreground-muted">
              Provider-neutral generation with nonce-delimited prompt-injection defense and AST validation.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {providersQuery.isLoading ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-border px-2.5 py-1 text-xs text-foreground-muted">
                <Loader2 className="h-3 w-3 animate-spin" />
                Checking providers…
              </span>
            ) : (
              providers.map((p) => (
                <button
                  key={p.name}
                  type="button"
                  title={p.reason ?? `Default model: ${p.default_model}`}
                  onClick={() => {
                    setSelectedProvider(p.name);
                    setModelOverride("");
                  }}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition ${
                    activeProviderName === p.name
                      ? "border-accent bg-accent-soft text-accent"
                      : "border-border bg-surface text-foreground-muted hover:text-foreground"
                  }`}
                >
                  {p.available ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                  ) : (
                    <XCircle className="h-3.5 w-3.5 text-foreground-muted" />
                  )}
                  {p.display_name}
                  <span className="text-[10px] opacity-80">
                    {p.available ? "ready" : "unavailable"}
                  </span>
                </button>
              ))
            )}
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          <div>
            <label htmlFor="gen-version" className="text-xs font-medium uppercase tracking-wider text-foreground-muted">
              Source Version
            </label>
            <select
              id="gen-version"
              className="input-field mt-1.5 py-2 text-xs"
              value={activeVersion?.id ?? ""}
              onChange={(e) => setTargetVersionId(e.target.value)}
            >
              {versions.map((v) => (
                <option key={v.id} value={v.id}>
                  v{v.version_number} ({v.file_count} file{v.file_count === 1 ? "" : "s"})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="gen-model" className="text-xs font-medium uppercase tracking-wider text-foreground-muted">
              Model (Optional Override)
            </label>
            <input
              id="gen-model"
              type="text"
              className="input-field mt-1.5 py-2 font-mono text-xs"
              placeholder={activeProviderInfo?.default_model ?? "Default provider model"}
              value={modelOverride}
              onChange={(e) => setModelOverride(e.target.value)}
            />
          </div>

          <div>
            <label htmlFor="gen-max" className="text-xs font-medium uppercase tracking-wider text-foreground-muted">
              Max Tests ({maxTests})
            </label>
            <input
              id="gen-max"
              type="range"
              min={1}
              max={30}
              value={maxTests}
              onChange={(e) => setMaxTests(Number(e.target.value))}
              className="mt-3 w-full accent-indigo-500"
            />
          </div>
        </div>

        {/* File & Symbol target selection */}
        <div className="grid gap-4 lg:grid-cols-2">
          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-foreground-muted">
              Target Files ({selectedFiles.length}/{activeVersion?.files.length ?? 0})
            </p>
            <div className="mt-2 flex max-h-32 flex-wrap gap-2 overflow-y-auto rounded-lg border border-border bg-surface p-2.5">
              {(activeVersion?.files ?? []).map((f) => {
                const active = selectedFiles.includes(f.path);
                return (
                  <button
                    key={f.path}
                    type="button"
                    onClick={() => toggleFile(f.path)}
                    className={`rounded-md border px-2.5 py-1 font-mono text-[11px] transition ${
                      active
                        ? "border-accent/50 bg-accent-soft text-accent"
                        : "border-border bg-surface-muted/40 text-foreground-muted hover:text-foreground"
                    }`}
                  >
                    {f.path}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-foreground-muted">
              AST Symbols (Optional Focus · {selectedSymbolIds.length} selected)
            </p>
            <div className="mt-2 flex max-h-32 flex-wrap gap-1.5 overflow-y-auto rounded-lg border border-border bg-surface p-2.5">
              {!matchingAnalysisRun ? (
                <span className="text-xs text-foreground-muted">
                  Run static analysis on this version to target specific functions/methods.
                </span>
              ) : availableSymbols.length === 0 ? (
                <span className="text-xs text-foreground-muted">No AST symbols found for selected files.</span>
              ) : (
                availableSymbols.map((sym) => {
                  const active = selectedSymbolIds.includes(sym.id);
                  return (
                    <button
                      key={sym.id}
                      type="button"
                      onClick={() => toggleSymbol(sym.id)}
                      className={`rounded-md border px-2 py-0.5 font-mono text-[11px] transition ${
                        active
                          ? "border-accent/50 bg-accent-soft text-accent"
                          : "border-border bg-surface-muted/40 text-foreground-muted hover:text-foreground"
                      }`}
                      title={`${sym.file_path}:${sym.start_line} · CC=${sym.cyclomatic_complexity}`}
                    >
                      {sym.qualified_name}
                    </button>
                  );
                })
              )}
            </div>
          </div>
        </div>

        {/* 10 Test Category chips */}
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs font-medium uppercase tracking-wider text-foreground-muted">
              Test Categories ({categories.length}/10)
            </p>
            <div className="flex gap-2 text-[11px]">
              <button
                type="button"
                className="text-accent hover:underline"
                onClick={() => setCategories([...allCategories])}
              >
                Select all
              </button>
              <button
                type="button"
                className="text-foreground-muted hover:text-foreground hover:underline"
                onClick={() => setCategories(DEFAULT_CATEGORIES)}
              >
                Reset defaults
              </button>
            </div>
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            {allCategories.map((cat) => {
              const active = categories.includes(cat);
              return (
                <button
                  key={cat}
                  type="button"
                  title={categoryDescriptions[cat] ?? ""}
                  onClick={() => toggleCategory(cat)}
                  className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                    active
                      ? "border-accent/50 bg-accent-soft text-accent"
                      : "border-border bg-surface text-foreground-muted hover:text-foreground"
                  }`}
                >
                  {CATEGORY_LABELS[cat] ?? cat}
                </button>
              );
            })}
          </div>
        </div>

        {/* Separate behavioral spec textarea */}
        <div>
          <label htmlFor="gen-spec" className="text-xs font-medium uppercase tracking-wider text-foreground-muted">
            Behavioral Specification (Optional — Recommended for Oracle Separation)
          </label>
          <textarea
            id="gen-spec"
            rows={3}
            className="input-field mt-1.5 text-xs"
            placeholder="Describe expected business rules, edge cases, and error contracts separately from the implementation so tests verify intended behavior instead of mirroring bugs…"
            value={behavioralSpec}
            onChange={(e) => setBehavioralSpec(e.target.value)}
          />
        </div>

        {genError && (
          <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
            {genError}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
          <span className="text-xs text-foreground-muted">
            {activeProviderInfo?.available
              ? `Ready via ${activeProviderInfo.display_name} (${modelOverride.trim() || activeProviderInfo.default_model})`
              : activeProviderInfo?.reason || "Select an available AI provider to generate tests."}
          </span>
          <button
            type="button"
            className="btn-primary py-2 text-xs"
            disabled={
              generateMutation.isPending ||
              !activeProviderInfo?.available ||
              selectedFiles.length === 0
            }
            onClick={() => generateMutation.mutate()}
          >
            {generateMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Sparkles className="h-3.5 w-3.5" />
            )}
            {generateMutation.isPending ? "Generating & Validating…" : "Generate Candidate Tests"}
          </button>
        </div>
      </div>

      {/* History & Results */}
      {testRuns.length > 0 && (
        <div className="space-y-5">
          <div className="card flex flex-wrap items-center justify-between gap-3 p-4">
            <div className="flex flex-wrap items-center gap-3">
              <label htmlFor="gen-run-select" className="text-xs font-medium uppercase tracking-wider text-foreground-muted">
                Generation Run
              </label>
              <select
                id="gen-run-select"
                className="input-field w-auto min-w-[260px] py-1.5 text-xs"
                value={activeGenRunSummary?.id ?? ""}
                onChange={(e) => {
                  setSelectedGenRunId(e.target.value);
                  setExpandedTestId(null);
                }}
              >
                {testRuns.map((r) => (
                  <option key={r.id} value={r.id}>
                    v{r.version_number} · {r.provider}/{r.model} · {r.status} ·{" "}
                    {r.validation_summary.total_candidates} tests (
                    {new Date(r.created_at).toLocaleString()})
                  </option>
                ))}
              </select>
            </div>
            {detail && (
              <span className="rounded border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 font-mono text-[11px] font-semibold text-amber-300">
                {detail.provenance}
              </span>
            )}
          </div>

          {runDetailQuery.isLoading ? (
            <div className="card flex items-center justify-center py-14 text-sm text-foreground-muted">
              <Loader2 className="mr-2 h-4 w-4 animate-spin text-accent" />
              Loading generation run details…
            </div>
          ) : detail ? (
            <>
              {/* Metadata strip */}
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
                <div className="card p-3.5">
                  <p className="text-[11px] uppercase tracking-wider text-foreground-muted">Status</p>
                  <p className="mt-1 text-sm font-semibold">{detail.status}</p>
                  <p className="mt-0.5 font-mono text-[10px] text-foreground-muted">
                    retries: {detail.retry_count}
                  </p>
                </div>
                <div className="card p-3.5">
                  <p className="text-[11px] uppercase tracking-wider text-foreground-muted">Tokens</p>
                  <p className="mt-1 text-sm font-semibold tabular-nums">
                    {detail.usage.total_tokens ?? "N/A"}
                  </p>
                  <p className="mt-0.5 font-mono text-[10px] text-foreground-muted">
                    {detail.usage.prompt_tokens ?? "—"} in / {detail.usage.completion_tokens ?? "—"} out
                  </p>
                </div>
                <div className="card p-3.5">
                  <p className="text-[11px] uppercase tracking-wider text-foreground-muted">Est. Cost</p>
                  <p className="mt-1 text-sm font-semibold tabular-nums">
                    {formatCost(detail.usage.estimated_cost_usd)}
                  </p>
                  <p className="mt-0.5 text-[10px] text-foreground-muted">Approximate USD</p>
                </div>
                <div className="card p-3.5">
                  <p className="text-[11px] uppercase tracking-wider text-foreground-muted">Latency</p>
                  <p className="mt-1 text-sm font-semibold tabular-nums">
                    {detail.latency_ms.toFixed(0)} ms
                  </p>
                  <p className="mt-0.5 font-mono text-[10px] text-foreground-muted">
                    {detail.provider}
                  </p>
                </div>
                <div className="card p-3.5">
                  <p className="text-[11px] uppercase tracking-wider text-foreground-muted">AST Validation</p>
                  <p className="mt-1 text-sm font-semibold tabular-nums">
                    {detail.validation_summary.valid_count} valid ·{" "}
                    {detail.validation_summary.warning_count} warn ·{" "}
                    {detail.validation_summary.invalid_count} inv
                  </p>
                  <p className="mt-0.5 text-[10px] text-foreground-muted">
                    {detail.validation_summary.has_assertion_count}/{detail.validation_summary.total_candidates} w/ assert
                  </p>
                </div>
                <div className="card p-3.5">
                  <p className="text-[11px] uppercase tracking-wider text-foreground-muted">Review State</p>
                  <p className="mt-1 text-sm font-semibold tabular-nums">
                    {detail.validation_summary.approved_count} approved
                  </p>
                  <p className="mt-0.5 text-[10px] text-foreground-muted">
                    {detail.validation_summary.pending_count} pending · {detail.validation_summary.rejected_count} rejected
                  </p>
                </div>
              </div>

              {detail.prompt_injection_flags.length > 0 && (
                <div className="flex items-start gap-2.5 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                  <div>
                    <p className="font-semibold">Prompt-Injection Signals Detected in Untrusted Input</p>
                    <p className="mt-1 font-mono text-[11px]">
                      {detail.prompt_injection_flags.join(" · ")}
                    </p>
                  </div>
                </div>
              )}

              {detail.status === "FAILED" && detail.error_message && (
                <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
                  <strong>{detail.error_code ?? "FAILED"}:</strong> {detail.error_message}
                </div>
              )}

              {detail.summary && (
                <div className="card p-4 text-xs text-foreground-muted">
                  <span className="font-semibold text-foreground">AI Summary: </span>
                  {detail.summary}
                  <span className="ml-2 font-mono text-[10px] opacity-75">
                    (prompt sha256: {detail.prompt_sha256.slice(0, 12)}…)
                  </span>
                </div>
              )}

              {/* Candidate cards + Assembled pytest suite */}
              <div className="grid gap-5 xl:grid-cols-12">
                <div className="space-y-3 xl:col-span-6">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-foreground-muted">
                    Candidate Tests ({detail.tests.length})
                  </h3>
                  {detail.tests.length === 0 ? (
                    <div className="card p-8 text-center text-xs text-foreground-muted">
                      No candidate tests were returned for this run.
                    </div>
                  ) : (
                    detail.tests.map((test: GeneratedTestItem) => {
                      const expanded = expandedTestId === test.id;
                      return (
                        <div key={test.id} className="card p-4 space-y-2.5">
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <button
                              type="button"
                              className="text-left"
                              onClick={() => setExpandedTestId(expanded ? null : test.id)}
                            >
                              <p className="font-mono text-xs font-semibold text-foreground hover:text-accent">
                                {test.name}
                              </p>
                              <p className="mt-0.5 text-[11px] text-foreground-muted">
                                {test.target_file}
                                {test.target_symbol ? ` :: ${test.target_symbol}` : ""}
                              </p>
                            </button>
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="rounded border border-border bg-surface-muted px-2 py-0.5 text-[10px] font-medium text-foreground-muted">
                                {CATEGORY_LABELS[test.category] ?? test.category}
                              </span>
                              <span
                                className={`rounded border px-2 py-0.5 text-[10px] font-semibold ${VALIDATION_BADGE[test.validation_status]}`}
                              >
                                {test.validation_status}
                              </span>
                              <span
                                className={`rounded border px-2 py-0.5 text-[10px] font-semibold ${APPROVAL_BADGE[test.approval_status]}`}
                              >
                                {test.approval_status}
                              </span>
                            </div>
                          </div>

                          <p className="text-xs text-foreground-muted">
                            {test.description || "No description provided."}
                          </p>

                          {(test.safety_warnings.length > 0 || test.validation_issues.length > 0) && (
                            <div className="space-y-1 rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-[11px] text-amber-200">
                              {[...test.safety_warnings, ...test.validation_issues].map((w, idx) => (
                                <div key={idx} className="flex items-start gap-1.5">
                                  <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0 text-amber-400" />
                                  <span>{w}</span>
                                </div>
                              ))}
                            </div>
                          )}

                          {expanded && (
                            <pre className="max-h-64 overflow-auto rounded-lg border border-border bg-surface p-3 font-mono text-[11px] text-foreground">
                              {test.code || "# empty"}
                            </pre>
                          )}

                          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2.5 text-[11px]">
                            <span className="text-foreground-muted">
                              {test.has_assertions
                                ? `${test.assertion_count} assertion(s)`
                                : "No assertions detected"}
                            </span>
                            <div className="flex items-center gap-1.5">
                              <button
                                type="button"
                                disabled={approvalMutation.isPending}
                                onClick={() =>
                                  approvalMutation.mutate({ testId: test.id, status: "APPROVED" })
                                }
                                className="inline-flex items-center gap-1 rounded-md border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-300 hover:bg-emerald-500/20"
                              >
                                <Check className="h-3 w-3" />
                                Approve
                              </button>
                              <button
                                type="button"
                                disabled={approvalMutation.isPending}
                                onClick={() =>
                                  approvalMutation.mutate({ testId: test.id, status: "REJECTED" })
                                }
                                className="inline-flex items-center gap-1 rounded-md border border-rose-500/40 bg-rose-500/10 px-2.5 py-1 text-[11px] font-medium text-rose-300 hover:bg-rose-500/20"
                              >
                                <X className="h-3 w-3" />
                                Reject
                              </button>
                              {test.approval_status !== "PENDING" && (
                                <button
                                  type="button"
                                  disabled={approvalMutation.isPending}
                                  onClick={() =>
                                    approvalMutation.mutate({ testId: test.id, status: "PENDING" })
                                  }
                                  className="inline-flex items-center gap-1 rounded-md border border-border bg-surface px-2 py-1 text-[11px] text-foreground-muted hover:text-foreground"
                                >
                                  <RotateCcw className="h-3 w-3" />
                                  Reset
                                </button>
                              )}
                            </div>
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>

                {/* Assembled pytest Monaco Editor */}
                <div className="space-y-3 xl:col-span-6">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => setSuiteMode("all")}
                        className={`rounded-md px-2.5 py-1 text-xs font-medium ${
                          suiteMode === "all"
                            ? "bg-accent-soft text-accent"
                            : "text-foreground-muted hover:bg-surface-muted"
                        }`}
                      >
                        All Valid Tests
                      </button>
                      <button
                        type="button"
                        onClick={() => setSuiteMode("approved")}
                        className={`rounded-md px-2.5 py-1 text-xs font-medium ${
                          suiteMode === "approved"
                            ? "bg-accent-soft text-accent"
                            : "text-foreground-muted hover:bg-surface-muted"
                        }`}
                      >
                        Approved Only ({detail.validation_summary.approved_count})
                      </button>
                    </div>
                    <div className="flex items-center gap-2">
                      <button type="button" className="btn-secondary py-1.5 text-xs" onClick={handleCopy}>
                        {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                        {copied ? "Copied" : "Copy"}
                      </button>
                      <button type="button" className="btn-secondary py-1.5 text-xs" onClick={handleDownload}>
                        <Download className="h-3.5 w-3.5" />
                        Download .py
                      </button>
                    </div>
                  </div>

                  <div className="card overflow-hidden">
                    <div className="h-[560px]">
                      <Editor
                        height="100%"
                        language="python"
                        theme={theme === "dark" ? "vs-dark" : "light"}
                        value={displayedCode}
                        options={{
                          readOnly: true,
                          minimap: { enabled: false },
                          fontSize: 12,
                          scrollBeyondLastLine: false,
                          wordWrap: "on",
                        }}
                      />
                    </div>
                  </div>
                </div>
              </div>
            </>
          ) : null}
        </div>
      )}
    </div>
  );
}
