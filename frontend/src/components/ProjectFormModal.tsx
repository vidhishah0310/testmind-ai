import { useState } from "react";
import { Loader2, X } from "lucide-react";

interface ProjectFormModalProps {
  open: boolean;
  mode: "create" | "edit";
  initialName?: string;
  initialDescription?: string;
  isBusy?: boolean;
  errorMessage?: string | null;
  onSubmit: (values: { name: string; description: string }) => void;
  onClose: () => void;
}

export function ProjectFormModal({
  open,
  mode,
  initialName = "",
  initialDescription = "",
  isBusy = false,
  errorMessage = null,
  onSubmit,
  onClose,
}: ProjectFormModalProps) {
  const [name, setName] = useState(initialName);
  const [description, setDescription] = useState(initialDescription);
  const [localError, setLocalError] = useState<string | null>(null);

  if (!open) return null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleanName = name.trim();
    if (cleanName.length < 2) {
      setLocalError("Project name must be at least 2 characters.");
      return;
    }
    setLocalError(null);
    onSubmit({ name: cleanName, description: description.trim() });
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
    >
      <div className="card w-full max-w-lg p-6 shadow-2xl">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold text-foreground">
            {mode === "create" ? "Create new project" : "Edit project"}
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-foreground-muted hover:bg-surface-muted hover:text-foreground"
            aria-label="Close dialog"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div>
            <label htmlFor="project-name" className="mb-1.5 block text-sm font-medium text-foreground">
              Project name
            </label>
            <input
              id="project-name"
              type="text"
              className="input-field"
              placeholder="e.g., billing-engine"
              maxLength={120}
              value={name}
              onChange={(e) => setName(e.target.value)}
              autoFocus
              required
            />
          </div>

          <div>
            <label
              htmlFor="project-description"
              className="mb-1.5 block text-sm font-medium text-foreground"
            >
              Description <span className="font-normal text-foreground-muted">(optional)</span>
            </label>
            <textarea
              id="project-description"
              rows={3}
              className="input-field resize-none"
              placeholder="Brief summary of the Python module or research benchmark scope."
              maxLength={1000}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>

          {(localError || errorMessage) && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-sm text-rose-300">
              {localError ?? errorMessage}
            </div>
          )}

          <div className="flex items-center justify-end gap-2.5 pt-2">
            <button type="button" className="btn-secondary" onClick={onClose} disabled={isBusy}>
              Cancel
            </button>
            <button type="submit" className="btn-primary" disabled={isBusy}>
              {isBusy && <Loader2 className="h-4 w-4 animate-spin" />}
              {mode === "create" ? "Create project" : "Save changes"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
