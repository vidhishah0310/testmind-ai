import { useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowLeft,
  Clock,
  Code2,
  FlaskConical,
  LayoutList,
  Loader2,
  Pencil,
  ShieldAlert,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { ProjectFormModal } from "../components/ProjectFormModal";
import { SourceViewerTab } from "../components/workspace/SourceViewerTab";
import { StaticAnalysisTab } from "../components/workspace/StaticAnalysisTab";
import { TestGenerationTab } from "../components/workspace/TestGenerationTab";
import { UploadSourceTab } from "../components/workspace/UploadSourceTab";
import { api, ApiClientError } from "../lib/api";
import type { SourceIngestionResponse } from "../types/api";

type WorkspaceTab = "overview" | "upload" | "viewer" | "analysis" | "ai-tests";

const UPCOMING_STAGES = [
  { phase: "Phase 4", label: "Isolated Docker Execution Engine & pytest Runner" },
  { phase: "Phase 5", label: "Coverage, Mutation Testing & Defect Intelligence" },
  { phase: "Phase 6", label: "Feedback-Driven Test Improvement Loop" },
  { phase: "Phase 7", label: "Human-Approved AI-Assisted Self-Healing" },
  { phase: "Phase 8", label: "Research Laboratory & Benchmark Comparison" },
];

export function ProjectWorkspacePage() {
  const { projectId = "" } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const rawTab = searchParams.get("tab") as WorkspaceTab | null;
  const activeTab: WorkspaceTab =
    rawTab && ["overview", "upload", "viewer", "analysis", "ai-tests"].includes(rawTab)
      ? rawTab
      : "overview";

  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [selectedVersionId, setSelectedVersionId] = useState("");
  const [selectedFilePath, setSelectedFilePath] = useState("");
  const [selectedRunId, setSelectedRunId] = useState("");
  const [targetLine, setTargetLine] = useState<number | null>(null);

  const setTab = (tab: WorkspaceTab) => {
    setSearchParams({ tab }, { replace: true });
  };

  const projectQuery = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => api.getProject(projectId),
    enabled: Boolean(projectId),
  });

  const versionsQuery = useQuery({
    queryKey: ["project-versions", projectId],
    queryFn: () => api.listVersions(projectId),
    enabled: Boolean(projectId),
  });

  const runsQuery = useQuery({
    queryKey: ["project-runs", projectId],
    queryFn: () => api.listProjectRuns(projectId),
    enabled: Boolean(projectId),
  });

  const versions = versionsQuery.data ?? [];
  const runs = runsQuery.data ?? [];

  const latestVersion = useMemo(() => versions[0], [versions]);
  const latestRun = useMemo(() => runs[0], [runs]);

  const updateMutation = useMutation({
    mutationFn: (data: { name: string; description: string }) => api.updateProject(projectId, data),
    onSuccess: (updated) => {
      queryClient.setQueryData(["project", projectId], updated);
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      setEditOpen(false);
      setFormError(null);
    },
    onError: (err) => {
      setFormError(err instanceof ApiClientError ? err.message : "Failed to update project.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => api.deleteProject(projectId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      navigate("/dashboard", { replace: true });
    },
  });

  const handleIngested = (result: SourceIngestionResponse) => {
    queryClient.invalidateQueries({ queryKey: ["project", projectId] });
    queryClient.invalidateQueries({ queryKey: ["projects"] });
    queryClient.invalidateQueries({ queryKey: ["project-versions", projectId] });
    queryClient.invalidateQueries({ queryKey: ["project-runs", projectId] });

    setSelectedVersionId(result.source_version.id);
    setSelectedFilePath(result.source_version.files[0]?.path ?? "");

    if (result.analysis_run) {
      setSelectedRunId(result.analysis_run.id);
      setNotice(
        `Saved immutable snapshot v${result.source_version.version_number} and completed static analysis (${result.analysis_run.summary.finding_count} findings).`
      );
      setTab("analysis");
    } else {
      setNotice(`Saved immutable snapshot v${result.source_version.version_number}.`);
      setTab("viewer");
    }
  };

  const handleOpenInViewer = (versionId: string, filePath: string, line: number) => {
    setSelectedVersionId(versionId);
    setSelectedFilePath(filePath);
    setTargetLine(line);
    setTab("viewer");
  };

  if (projectQuery.isLoading) {
    return (
      <div className="card flex items-center justify-center py-20 text-sm text-foreground-muted">
        <Loader2 className="mr-2.5 h-5 w-5 animate-spin text-accent" />
        Loading project workspace…
      </div>
    );
  }

  if (projectQuery.isError || !projectQuery.data) {
    return (
      <div className="card p-6">
        <div className="flex items-start gap-3">
          <AlertCircle className="mt-0.5 h-5 w-5 text-rose-400" />
          <div>
            <h1 className="text-base font-semibold">Project unavailable</h1>
            <p className="mt-1 text-sm text-foreground-muted">
              {projectQuery.error instanceof ApiClientError
                ? projectQuery.error.message
                : "This project could not be found."}
            </p>
            <Link to="/dashboard" className="btn-secondary mt-4 py-2 text-xs">
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to projects
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const project = projectQuery.data;

  const tabs: Array<{ id: WorkspaceTab; label: string; icon: typeof LayoutList }> = [
    { id: "overview", label: "Overview", icon: LayoutList },
    { id: "upload", label: "Upload Source", icon: Upload },
    { id: "viewer", label: `Source Viewer (${versions.length})`, icon: Code2 },
    { id: "analysis", label: `Static Analysis (${runs.length})`, icon: ShieldAlert },
    { id: "ai-tests", label: "AI Test Studio", icon: Sparkles },
  ];

  return (
    <div className="space-y-5">
      <Link
        to="/dashboard"
        className="inline-flex items-center gap-1.5 text-sm text-foreground-muted hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        All projects
      </Link>

      {/* Project header */}
      <div className="card flex flex-col justify-between gap-4 p-6 md:flex-row md:items-start">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight">{project.name}</h1>
            <span className="rounded-md bg-surface-muted px-2 py-0.5 font-mono text-xs uppercase text-foreground-muted">
              {project.language}
            </span>
          </div>
          <p className="mt-2 max-w-2xl text-sm text-foreground-muted">
            {project.description || "No description provided for this project."}
          </p>
          <div className="mt-4 flex flex-wrap gap-4 text-xs text-foreground-muted">
            <span className="inline-flex items-center gap-1.5">
              <Code2 className="h-3.5 w-3.5" />
              Latest version: v{project.latest_version_number}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <FlaskConical className="h-3.5 w-3.5" />
              Analysis runs: {project.run_count}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Clock className="h-3.5 w-3.5" />
              Updated {new Date(project.updated_at).toLocaleString()}
            </span>
          </div>
        </div>

        <div className="flex shrink-0 gap-2">
          <button
            type="button"
            className="btn-secondary py-2"
            onClick={() => {
              setFormError(null);
              setEditOpen(true);
            }}
          >
            <Pencil className="h-4 w-4" />
            Rename
          </button>
          <button
            type="button"
            className="btn-secondary py-2 text-rose-400 hover:border-rose-500/40 hover:bg-rose-500/10"
            onClick={() => setDeleteOpen(true)}
          >
            <Trash2 className="h-4 w-4" />
            Delete
          </button>
        </div>
      </div>

      {/* Navigation tabs */}
      <div className="flex flex-wrap gap-2 border-b border-border pb-3">
        {tabs.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition ${
              activeTab === id
                ? "bg-accent-soft text-accent"
                : "text-foreground-muted hover:bg-surface-muted hover:text-foreground"
            }`}
          >
            <Icon className="h-4 w-4" />
            {label}
          </button>
        ))}
      </div>

      {notice && (
        <div className="flex items-center justify-between rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-sm text-emerald-300">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="text-xs hover:underline">
            Dismiss
          </button>
        </div>
      )}

      {activeTab === "overview" && (
        <div className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="card p-5">
              <p className="text-xs uppercase tracking-wider text-foreground-muted">Latest Snapshot</p>
              <p className="mt-2 text-xl font-bold">
                {latestVersion ? `v${latestVersion.version_number}` : "None yet"}
              </p>
              <p className="mt-1 text-xs text-foreground-muted">
                {latestVersion
                  ? `${latestVersion.file_count} file(s) · ${(latestVersion.total_bytes / 1024).toFixed(1)} KB`
                  : "Upload Python source to begin."}
              </p>
            </div>
            <div className="card p-5">
              <p className="text-xs uppercase tracking-wider text-foreground-muted">
                Functions Extracted
              </p>
              <p className="mt-2 text-xl font-bold tabular-nums">
                {latestRun ? latestRun.summary.function_count : "—"}
              </p>
              <p className="mt-1 text-xs text-foreground-muted">
                {latestRun
                  ? `${latestRun.summary.class_count} class(es) · max CC ${latestRun.summary.max_cyclomatic_complexity}`
                  : "Run static analysis to inspect."}
              </p>
            </div>
            <div className="card p-5">
              <p className="text-xs uppercase tracking-wider text-foreground-muted">
                Latest Static Findings
              </p>
              <p className="mt-2 text-xl font-bold tabular-nums">
                {latestRun ? latestRun.summary.finding_count : "—"}
              </p>
              <p className="mt-1 text-xs text-foreground-muted">
                {latestRun ? "Provenance: STATIC_ANALYSIS" : "No completed run yet."}
              </p>
            </div>
          </div>

          <div className="card flex flex-wrap items-center justify-between gap-4 p-6">
            <div>
              <h2 className="text-base font-semibold">AI Test Studio (Phase 3 Active)</h2>
              <p className="mt-1 text-sm text-foreground-muted">
                Generate provider-neutral pytest candidates (OpenAI / Gemini) with prompt-injection
                defenses, AST safety validation, and human approval tracking.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn-secondary" onClick={() => setTab("upload")}>
                <Upload className="h-4 w-4" />
                Upload Source
              </button>
              <button type="button" className="btn-primary" onClick={() => setTab("ai-tests")}>
                <Sparkles className="h-4 w-4" />
                Open AI Test Studio
              </button>
            </div>
          </div>

          <div className="card p-6">
            <h2 className="text-base font-semibold">Upcoming Pipeline Phases</h2>
            <ul className="mt-4 divide-y divide-border">
              {UPCOMING_STAGES.map((stage) => (
                <li key={stage.phase} className="flex items-center justify-between gap-4 py-3 text-sm">
                  <span className="text-foreground">{stage.label}</span>
                  <span className="shrink-0 rounded-full border border-border px-2.5 py-0.5 text-xs text-foreground-muted">
                    {stage.phase}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {activeTab === "upload" && (
        <UploadSourceTab projectId={projectId} onIngested={handleIngested} />
      )}

      {activeTab === "viewer" && (
        <SourceViewerTab
          projectId={projectId}
          versions={versions}
          runs={runs}
          selectedVersionId={selectedVersionId}
          onSelectVersion={setSelectedVersionId}
          selectedFilePath={selectedFilePath}
          onSelectFile={setSelectedFilePath}
          targetLine={targetLine}
          onClearTargetLine={() => setTargetLine(null)}
        />
      )}

      {activeTab === "analysis" && (
        <StaticAnalysisTab
          projectId={projectId}
          versions={versions}
          runs={runs}
          selectedRunId={selectedRunId}
          onSelectRun={setSelectedRunId}
          onOpenInViewer={handleOpenInViewer}
        />
      )}

      {activeTab === "ai-tests" && (
        <TestGenerationTab projectId={projectId} versions={versions} runs={runs} />
      )}

      <ProjectFormModal
        key={`ws-edit-${editOpen}-${project.updated_at}`}
        open={editOpen}
        mode="edit"
        initialName={project.name}
        initialDescription={project.description}
        isBusy={updateMutation.isPending}
        errorMessage={formError}
        onSubmit={(values) => updateMutation.mutate(values)}
        onClose={() => setEditOpen(false)}
      />

      <ConfirmDialog
        open={deleteOpen}
        title="Delete project?"
        description={`This permanently removes "${project.name}" along with its source versions, analysis runs, and static findings.`}
        confirmLabel="Delete project"
        isBusy={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
        onCancel={() => setDeleteOpen(false)}
      />
    </div>
  );
}
