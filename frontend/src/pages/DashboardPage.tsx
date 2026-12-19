import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowUpRight,
  FolderGit2,
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Trash2,
} from "lucide-react";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { ProjectFormModal } from "../components/ProjectFormModal";
import { api, ApiClientError } from "../lib/api";
import type { Project } from "../types/api";

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function DashboardPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [createOpen, setCreateOpen] = useState(false);
  const [editing, setEditing] = useState<Project | null>(null);
  const [deleting, setDeleting] = useState<Project | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const projectsQuery = useQuery({
    queryKey: ["projects", search, page],
    queryFn: () => api.listProjects({ search, page, pageSize: 12 }),
  });

  const createMutation = useMutation({
    mutationFn: api.createProject,
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      setCreateOpen(false);
      setFormError(null);
      setNotice(`Created project "${created.name}".`);
    },
    onError: (err) => {
      setFormError(err instanceof ApiClientError ? err.message : "Failed to create project.");
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: { name: string; description: string } }) =>
      api.updateProject(id, data),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["project", updated.id] });
      setEditing(null);
      setFormError(null);
      setNotice(`Updated project "${updated.name}".`);
    },
    onError: (err) => {
      setFormError(err instanceof ApiClientError ? err.message : "Failed to update project.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: api.deleteProject,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      const name = deleting?.name ?? "project";
      setDeleting(null);
      setNotice(`Deleted "${name}".`);
    },
    onError: (err) => {
      setNotice(err instanceof ApiClientError ? err.message : "Failed to delete project.");
      setDeleting(null);
    },
  });

  const items = projectsQuery.data?.items ?? [];
  const meta = projectsQuery.data?.meta;
  const totalVersions = items.reduce((acc, p) => acc + p.latest_version_number, 0);
  const totalRuns = items.reduce((acc, p) => acc + p.run_count, 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Projects</h1>
          <p className="mt-1 text-sm text-foreground-muted">
            Manage Python projects with immutable source version tracking.
          </p>
        </div>
        <button
          type="button"
          className="btn-primary shrink-0"
          onClick={() => {
            setFormError(null);
            setCreateOpen(true);
          }}
        >
          <Plus className="h-4 w-4" />
          New project
        </button>
      </div>

      {notice && (
        <div className="flex items-center justify-between rounded-lg border border-accent/30 bg-accent-soft px-4 py-2.5 text-sm text-accent">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="text-xs hover:underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Real stored counts only */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="card p-5">
          <p className="text-xs font-medium uppercase tracking-wider text-foreground-muted">
            Total Projects
          </p>
          <p className="mt-2 text-2xl font-bold tabular-nums">{meta?.total ?? "—"}</p>
        </div>
        <div className="card p-5">
          <p className="text-xs font-medium uppercase tracking-wider text-foreground-muted">
            Source Versions (Current Page)
          </p>
          <p className="mt-2 text-2xl font-bold tabular-nums">
            {projectsQuery.isSuccess ? totalVersions : "—"}
          </p>
        </div>
        <div className="card p-5">
          <p className="text-xs font-medium uppercase tracking-wider text-foreground-muted">
            Analysis Runs (Current Page)
          </p>
          <p className="mt-2 text-2xl font-bold tabular-nums">
            {projectsQuery.isSuccess ? totalRuns : "—"}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-3">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-foreground-muted" />
          <input
            type="search"
            className="input-field pl-9"
            placeholder="Search projects by name…"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
        </div>
        <button
          type="button"
          className="btn-secondary"
          onClick={() => void projectsQuery.refetch()}
          disabled={projectsQuery.isFetching}
          title="Refresh projects"
        >
          <RefreshCw className={`h-4 w-4 ${projectsQuery.isFetching ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {projectsQuery.isLoading ? (
        <div className="card flex items-center justify-center py-16 text-sm text-foreground-muted">
          <Loader2 className="mr-2.5 h-5 w-5 animate-spin text-accent" />
          Loading projects…
        </div>
      ) : projectsQuery.isError ? (
        <div className="card border-rose-500/30 p-6">
          <div className="flex items-start gap-3">
            <AlertCircle className="mt-0.5 h-5 w-5 text-rose-400" />
            <div>
              <h2 className="text-sm font-semibold text-foreground">Unable to load projects</h2>
              <p className="mt-1 text-sm text-foreground-muted">
                {projectsQuery.error instanceof ApiClientError
                  ? projectsQuery.error.message
                  : "An unexpected error occurred."}
              </p>
              <button
                type="button"
                className="btn-secondary mt-4 py-2 text-xs"
                onClick={() => void projectsQuery.refetch()}
              >
                Retry
              </button>
            </div>
          </div>
        </div>
      ) : items.length === 0 ? (
        <div className="card flex flex-col items-center justify-center px-6 py-16 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-surface-muted text-foreground-muted">
            <FolderGit2 className="h-6 w-6" />
          </div>
          <h2 className="mt-4 text-base font-semibold">
            {search.trim() ? "No matching projects found" : "No projects yet"}
          </h2>
          <p className="mt-1.5 max-w-sm text-sm text-foreground-muted">
            {search.trim()
              ? "Try a different search term or clear your filter."
              : "Create your first Python testing project to prepare for source ingestion and static analysis."}
          </p>
          {!search.trim() && (
            <button
              type="button"
              className="btn-primary mt-5"
              onClick={() => {
                setFormError(null);
                setCreateOpen(true);
              }}
            >
              <Plus className="h-4 w-4" />
              Create first project
            </button>
          )}
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {items.map((project) => (
            <div key={project.id} className="card flex flex-col justify-between p-5">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <Link
                    to={`/projects/${project.id}`}
                    className="group flex items-center gap-1.5 text-base font-semibold text-foreground hover:text-accent"
                  >
                    <span className="truncate">{project.name}</span>
                    <ArrowUpRight className="h-4 w-4 shrink-0 opacity-60 group-hover:opacity-100" />
                  </Link>
                  <span className="rounded-md bg-surface-muted px-2 py-0.5 font-mono text-[11px] uppercase text-foreground-muted">
                    {project.language}
                  </span>
                </div>
                <p className="mt-2 line-clamp-2 min-h-[2.5rem] text-sm text-foreground-muted">
                  {project.description || "No description provided."}
                </p>
              </div>

              <div className="mt-5 flex items-center justify-between border-t border-border pt-3.5 text-xs text-foreground-muted">
                <span>
                  v{project.latest_version_number} · {project.run_count} runs ·{" "}
                  {formatDate(project.updated_at)}
                </span>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => {
                      setFormError(null);
                      setEditing(project);
                    }}
                    className="rounded-md p-1.5 hover:bg-surface-muted hover:text-foreground"
                    title="Edit project"
                    aria-label={`Edit ${project.name}`}
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setDeleting(project)}
                    className="rounded-md p-1.5 hover:bg-rose-500/15 hover:text-rose-400"
                    title="Delete project"
                    aria-label={`Delete ${project.name}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {meta && meta.total_pages > 1 && (
        <div className="flex items-center justify-between border-t border-border pt-4 text-sm text-foreground-muted">
          <span>
            Page {meta.page} of {meta.total_pages} ({meta.total} projects)
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              className="btn-secondary py-1.5 text-xs"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              Previous
            </button>
            <button
              type="button"
              className="btn-secondary py-1.5 text-xs"
              disabled={page >= meta.total_pages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </button>
          </div>
        </div>
      )}

      <ProjectFormModal
        key={`create-${createOpen}`}
        open={createOpen}
        mode="create"
        isBusy={createMutation.isPending}
        errorMessage={formError}
        onSubmit={(values) => createMutation.mutate(values)}
        onClose={() => setCreateOpen(false)}
      />

      <ProjectFormModal
        key={editing ? `edit-${editing.id}` : "edit-closed"}
        open={Boolean(editing)}
        mode="edit"
        initialName={editing?.name ?? ""}
        initialDescription={editing?.description ?? ""}
        isBusy={updateMutation.isPending}
        errorMessage={formError}
        onSubmit={(values) => {
          if (editing) updateMutation.mutate({ id: editing.id, data: values });
        }}
        onClose={() => setEditing(null)}
      />

      <ConfirmDialog
        open={Boolean(deleting)}
        title="Delete project?"
        description={`This permanently removes "${deleting?.name ?? ""}" from your workspace. This action cannot be undone.`}
        confirmLabel="Delete project"
        isBusy={deleteMutation.isPending}
        onConfirm={() => {
          if (deleting) deleteMutation.mutate(deleting.id);
        }}
        onCancel={() => setDeleting(null)}
      />
    </div>
  );
}
