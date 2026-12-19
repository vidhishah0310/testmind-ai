import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowLeft,
  Clock,
  Code2,
  FlaskConical,
  Loader2,
  Pencil,
  Trash2,
} from "lucide-react";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { ProjectFormModal } from "../components/ProjectFormModal";
import { api, ApiClientError } from "../lib/api";

const UPCOMING_STAGES = [
  { phase: "Phase 2", label: "Source Upload, Immutable Snapshots, AST & Static Analysis" },
  { phase: "Phase 3", label: "AI-Powered Test Generation & Validation" },
  { phase: "Phase 4", label: "Isolated Docker Execution Engine & pytest Runner" },
  { phase: "Phase 5", label: "Coverage, Mutation Testing & Defect Intelligence" },
  { phase: "Phase 6", label: "Feedback-Driven Test Improvement Loop" },
  { phase: "Phase 7", label: "Human-Approved AI-Assisted Self-Healing" },
  { phase: "Phase 8", label: "Research Laboratory & Benchmark Comparison" },
];

export function ProjectWorkspacePage() {
  const { projectId = "" } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const projectQuery = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => api.getProject(projectId),
    enabled: Boolean(projectId),
  });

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

  return (
    <div className="space-y-6">
      <Link
        to="/dashboard"
        className="inline-flex items-center gap-1.5 text-sm text-foreground-muted hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        All projects
      </Link>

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

      <div className="card p-6">
        <h2 className="text-base font-semibold">Workspace Pipeline Status</h2>
        <p className="mt-1 text-sm text-foreground-muted">
          Phase 1 (Project foundation & ownership isolation) is active. Upcoming pipeline modules
          will appear here as each phase is implemented — no mock metrics are displayed.
        </p>
        <ul className="mt-5 divide-y divide-border">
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
        description={`This permanently removes "${project.name}". This action cannot be undone.`}
        confirmLabel="Delete project"
        isBusy={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
        onCancel={() => setDeleteOpen(false)}
      />
    </div>
  );
}
