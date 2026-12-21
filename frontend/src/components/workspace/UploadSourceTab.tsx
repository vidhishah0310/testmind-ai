import { useRef, useState } from "react";
import Editor from "@monaco-editor/react";
import { useMutation } from "@tanstack/react-query";
import { Code2, FileArchive, FileCode2, Loader2, ShieldCheck, Upload } from "lucide-react";
import { useTheme } from "../../context/ThemeContext";
import { api, ApiClientError } from "../../lib/api";
import type { SourceIngestionResponse } from "../../types/api";

type Mode = "file" | "zip" | "paste";

interface UploadSourceTabProps {
  projectId: string;
  onIngested: (result: SourceIngestionResponse) => void;
}

export function UploadSourceTab({ projectId, onIngested }: UploadSourceTabProps) {
  const { theme } = useTheme();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [mode, setMode] = useState<Mode>("paste");
  const [label, setLabel] = useState("");
  const [autoAnalyze, setAutoAnalyze] = useState(true);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [filename, setFilename] = useState("module.py");
  const [code, setCode] = useState(
    '"""Paste Python code to create an immutable source snapshot."""\n\ndef calculate_discount(price: float, percent: float) -> float:\n    if price < 0 or percent < 0:\n        raise ValueError("Inputs must be non-negative")\n    if percent > 100:\n        raise ValueError("Discount cannot exceed 100%")\n    return round(price * (1 - percent / 100), 2)\n'
  );
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const uploadMutation = useMutation({
    mutationFn: () => api.uploadSource(projectId, selectedFiles, { label, autoAnalyze }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setSelectedFiles([]);
      setLabel("");
      onIngested(res);
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Upload failed.");
    },
  });

  const pasteMutation = useMutation({
    mutationFn: () =>
      api.pasteSource(projectId, {
        filename: filename.trim(),
        content: code,
        label: label.trim(),
        auto_analyze: autoAnalyze,
      }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setLabel("");
      onIngested(res);
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Failed to save source code.");
    },
  });

  const isBusy = uploadMutation.isPending || pasteMutation.isPending;

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setErrorMsg(null);
    const list = Array.from(e.target.files ?? []);
    setSelectedFiles(list);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);

    if (mode === "paste") {
      if (!filename.trim().endsWith(".py")) {
        setErrorMsg("Filename must end with '.py'.");
        return;
      }
      if (!code.trim()) {
        setErrorMsg("Paste some Python source code before submitting.");
        return;
      }
      pasteMutation.mutate();
      return;
    }

    if (selectedFiles.length === 0) {
      setErrorMsg(mode === "zip" ? "Select a .zip archive first." : "Select one or more .py files first.");
      return;
    }
    if (mode === "zip" && selectedFiles.length !== 1) {
      setErrorMsg("Upload a single .zip archive at a time.");
      return;
    }
    uploadMutation.mutate();
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      <div className="card p-5">
        <div className="flex flex-wrap gap-2">
          {[
            { id: "paste" as const, icon: Code2, label: "Paste Python Code" },
            { id: "file" as const, icon: FileCode2, label: "Upload .py File(s)" },
            { id: "zip" as const, icon: FileArchive, label: "Upload .zip Project" },
          ].map(({ id, icon: Icon, label: tabLabel }) => (
            <button
              key={id}
              type="button"
              onClick={() => {
                setMode(id);
                setSelectedFiles([]);
                setErrorMsg(null);
              }}
              className={`inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-sm font-medium transition ${
                mode === id
                  ? "border-accent/50 bg-accent-soft text-accent"
                  : "border-border bg-surface text-foreground-muted hover:text-foreground"
              }`}
            >
              <Icon className="h-4 w-4" />
              {tabLabel}
            </button>
          ))}
        </div>

        <div className="mt-5 grid gap-4 md:grid-cols-2">
          <div>
            <label htmlFor="snapshot-label" className="mb-1.5 block text-sm font-medium">
              Snapshot label <span className="font-normal text-foreground-muted">(optional)</span>
            </label>
            <input
              id="snapshot-label"
              type="text"
              maxLength={120}
              className="input-field"
              placeholder="e.g., Baseline before refactoring"
              value={label}
              onChange={(e) => setLabel(e.target.value)}
            />
          </div>

          {mode === "paste" && (
            <div>
              <label htmlFor="paste-filename" className="mb-1.5 block text-sm font-medium">
                Filename
              </label>
              <input
                id="paste-filename"
                type="text"
                maxLength={240}
                className="input-field font-mono"
                placeholder="pkg/module.py"
                value={filename}
                onChange={(e) => setFilename(e.target.value)}
                required
              />
            </div>
          )}
        </div>

        {mode === "paste" ? (
          <div className="mt-4 overflow-hidden rounded-lg border border-border">
            <Editor
              height="360px"
              defaultLanguage="python"
              theme={theme === "dark" ? "vs-dark" : "light"}
              value={code}
              onChange={(value) => setCode(value ?? "")}
              options={{
                minimap: { enabled: false },
                fontSize: 13,
                lineNumbers: "on",
                scrollBeyondLastLine: false,
                automaticLayout: true,
              }}
            />
          </div>
        ) : (
          <div className="mt-5">
            <input
              ref={fileInputRef}
              type="file"
              accept={mode === "zip" ? ".zip" : ".py"}
              multiple={mode === "file"}
              className="hidden"
              onChange={handleFileChange}
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="flex w-full flex-col items-center justify-center rounded-xl border border-dashed border-border bg-surface/60 px-6 py-12 text-center transition hover:border-accent/60 hover:bg-surface-muted/40"
            >
              <Upload className="h-8 w-8 text-accent" />
              <p className="mt-3 text-sm font-medium text-foreground">
                {mode === "zip"
                  ? "Click to select a Python project .zip archive"
                  : "Click to select one or more .py files"}
              </p>
              <p className="mt-1 text-xs text-foreground-muted">
                {mode === "zip"
                  ? "Max 5 MB archive, 100 .py files, 1 MB/file. Path traversal, symlinks & zip bombs are rejected."
                  : "Max 1 MB per file, 5 MB total, valid UTF-8 Python source only."}
              </p>
            </button>

            {selectedFiles.length > 0 && (
              <div className="mt-3 rounded-lg border border-border bg-surface p-3">
                <p className="text-xs font-medium text-foreground-muted">
                  Selected ({selectedFiles.length}):
                </p>
                <ul className="mt-1.5 space-y-1 text-xs font-mono text-foreground">
                  {selectedFiles.map((f) => (
                    <li key={`${f.name}-${f.size}`} className="flex items-center justify-between gap-2">
                      <span className="truncate">{f.name}</span>
                      <span className="shrink-0 text-foreground-muted">
                        {(f.size / 1024).toFixed(1)} KB
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}

        <div className="mt-5 flex flex-col justify-between gap-4 border-t border-border pt-4 sm:flex-row sm:items-center">
          <label className="flex cursor-pointer items-center gap-2.5 text-sm text-foreground">
            <input
              type="checkbox"
              className="h-4 w-4 rounded border-border accent-sky-400"
              checked={autoAnalyze}
              onChange={(e) => setAutoAnalyze(e.target.checked)}
            />
            <span>Run AST + Ruff + Bandit static analysis immediately</span>
          </label>

          <button type="submit" className="btn-primary shrink-0" disabled={isBusy}>
            {isBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
            {isBusy
              ? autoAnalyze
                ? "Saving & analyzing…"
                : "Saving snapshot…"
              : autoAnalyze
                ? "Save Snapshot & Analyze"
                : "Save Immutable Snapshot"}
          </button>
        </div>

        <p className="mt-3 flex items-center gap-1.5 text-xs text-foreground-muted">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
          Uploaded code is never imported or executed on the API server. Each upload creates a new immutable version.
        </p>

        {errorMsg && (
          <div className="mt-4 rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
            {errorMsg}
          </div>
        )}
      </div>
    </form>
  );
}
