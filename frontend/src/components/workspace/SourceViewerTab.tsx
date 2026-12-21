import { useEffect, useMemo, useRef, useState } from "react";
import Editor, { type OnMount } from "@monaco-editor/react";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  Box,
  Code2,
  FileCode2,
  GitBranch,
  Loader2,
  Lock,
  Search,
} from "lucide-react";
import { useTheme } from "../../context/ThemeContext";
import { api, ApiClientError } from "../../lib/api";
import type { AnalysisRunSummary, SourceVersion } from "../../types/api";

interface SourceViewerTabProps {
  projectId: string;
  versions: SourceVersion[];
  runs: AnalysisRunSummary[];
  selectedVersionId: string;
  onSelectVersion: (id: string) => void;
  selectedFilePath: string;
  onSelectFile: (path: string) => void;
  targetLine: number | null;
  onClearTargetLine: () => void;
}

type SymbolTab = "functions" | "classes" | "imports";

export function SourceViewerTab({
  projectId,
  versions,
  runs,
  selectedVersionId,
  onSelectVersion,
  selectedFilePath,
  onSelectFile,
  targetLine,
  onClearTargetLine,
}: SourceViewerTabProps) {
  const { theme } = useTheme();
  const editorRef = useRef<Parameters<OnMount>[0] | null>(null);
  const [symbolTab, setSymbolTab] = useState<SymbolTab>("functions");
  const [symbolSearch, setSymbolSearch] = useState("");
  const [selectedFunctionId, setSelectedFunctionId] = useState<string | null>(null);

  const activeVersion = useMemo(
    () => versions.find((v) => v.id === selectedVersionId) ?? versions[0],
    [versions, selectedVersionId]
  );

  const effectivePath = useMemo(() => {
    if (!activeVersion) return "";
    if (activeVersion.files.some((f) => f.path === selectedFilePath)) return selectedFilePath;
    return activeVersion.files[0]?.path ?? "";
  }, [activeVersion, selectedFilePath]);

  const matchingRun = useMemo(() => {
    if (!activeVersion) return undefined;
    return runs.find((r) => r.source_version_id === activeVersion.id && r.state === "COMPLETED");
  }, [runs, activeVersion]);

  const fileQuery = useQuery({
    queryKey: ["source-file", projectId, activeVersion?.id, effectivePath],
    queryFn: () => api.getVersionFile(projectId, activeVersion!.id, effectivePath),
    enabled: Boolean(activeVersion && effectivePath),
  });

  const symbolsQuery = useQuery({
    queryKey: ["run-symbols", matchingRun?.id, effectivePath],
    queryFn: () => api.getRunSymbols(matchingRun!.id, { filePath: effectivePath }),
    enabled: Boolean(matchingRun && effectivePath),
  });

  const jumpToLine = (line: number) => {
    const editor = editorRef.current;
    if (!editor) return;
    editor.revealLineInCenter(line);
    editor.setPosition({ lineNumber: line, column: 1 });
    editor.focus();
  };

  useEffect(() => {
    if (targetLine && fileQuery.data && editorRef.current) {
      jumpToLine(targetLine);
      onClearTargetLine();
    }
  }, [targetLine, fileQuery.data, onClearTargetLine]);

  if (versions.length === 0) {
    return (
      <div className="card px-6 py-16 text-center">
        <Code2 className="mx-auto h-8 w-8 text-foreground-muted" />
        <h2 className="mt-4 text-base font-semibold">No source snapshots yet</h2>
        <p className="mt-1.5 text-sm text-foreground-muted">
          Upload Python files, a ZIP archive, or paste code in the Upload Source tab to inspect it here.
        </p>
      </div>
    );
  }

  const filteredFunctions = (symbolsQuery.data?.functions ?? []).filter((fn) =>
    symbolSearch.trim()
      ? fn.qualified_name.toLowerCase().includes(symbolSearch.trim().toLowerCase())
      : true
  );
  const currentFileMetrics = symbolsQuery.data?.files.find((f) => f.file_path === effectivePath);

  return (
    <div className="space-y-4">
      {/* Version selector bar */}
      <div className="card flex flex-col justify-between gap-3 p-4 md:flex-row md:items-center">
        <div className="flex flex-wrap items-center gap-3">
          <label htmlFor="viewer-version" className="text-xs font-medium uppercase tracking-wider text-foreground-muted">
            Snapshot
          </label>
          <select
            id="viewer-version"
            className="input-field w-auto min-w-[240px] py-1.5"
            value={activeVersion?.id ?? ""}
            onChange={(e) => {
              onSelectVersion(e.target.value);
              setSelectedFunctionId(null);
            }}
          >
            {versions.map((v) => (
              <option key={v.id} value={v.id}>
                v{v.version_number} — {v.label || v.ingestion_method} ({v.file_count} file
                {v.file_count === 1 ? "" : "s"})
              </option>
            ))}
          </select>
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-400">
            <Lock className="h-3 w-3" />
            Immutable
          </span>
        </div>

        {activeVersion && (
          <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] text-foreground-muted">
            <span>SHA-256: {activeVersion.content_sha256.slice(0, 12)}…</span>
            <span>{(activeVersion.total_bytes / 1024).toFixed(1)} KB</span>
            <span>{activeVersion.ingestion_method}</span>
          </div>
        )}
      </div>

      {activeVersion && activeVersion.skipped_files.length > 0 && (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
          Skipped {activeVersion.skipped_files.length} non-Python/ignored ZIP entr
          {activeVersion.skipped_files.length === 1 ? "y" : "ies"}:{" "}
          <span className="font-mono">{activeVersion.skipped_files.slice(0, 5).join(", ")}</span>
          {activeVersion.skipped_files.length > 5 ? "…" : ""}
        </div>
      )}

      {/* Three-pane IDE layout */}
      <div className="grid gap-4 lg:grid-cols-12">
        {/* File Tree */}
        <div className="card flex flex-col p-3 lg:col-span-3">
          <p className="mb-2 px-2 text-xs font-medium uppercase tracking-wider text-foreground-muted">
            Files ({activeVersion?.files.length ?? 0})
          </p>
          <div className="max-h-[520px] space-y-1 overflow-y-auto">
            {activeVersion?.files.map((f) => {
              const active = f.path === effectivePath;
              return (
                <button
                  key={f.path}
                  type="button"
                  onClick={() => {
                    onSelectFile(f.path);
                    setSelectedFunctionId(null);
                  }}
                  className={`flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-xs transition ${
                    active
                      ? "bg-accent-soft text-accent"
                      : "text-foreground-muted hover:bg-surface-muted hover:text-foreground"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-2 font-mono">
                    <FileCode2 className="h-3.5 w-3.5 shrink-0" />
                    <span className="truncate">{f.path}</span>
                  </span>
                  <span className="shrink-0 text-[10px] opacity-75">{f.line_count}L</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Monaco Code Viewer */}
        <div className="card flex flex-col overflow-hidden lg:col-span-6">
          <div className="flex items-center justify-between border-b border-border bg-surface-muted/40 px-4 py-2 text-xs">
            <span className="truncate font-mono text-foreground">{effectivePath}</span>
            {currentFileMetrics && !currentFileMetrics.parse_ok && (
              <span className="inline-flex shrink-0 items-center gap-1 text-rose-400">
                <AlertTriangle className="h-3.5 w-3.5" />
                Syntax error
              </span>
            )}
          </div>

          {fileQuery.isLoading ? (
            <div className="flex h-[520px] items-center justify-center text-sm text-foreground-muted">
              <Loader2 className="mr-2 h-4 w-4 animate-spin text-accent" />
              Loading snapshot file…
            </div>
          ) : fileQuery.isError ? (
            <div className="flex h-[520px] items-center justify-center p-6 text-center text-sm text-rose-300">
              {fileQuery.error instanceof ApiClientError
                ? fileQuery.error.message
                : "Failed to load file contents."}
            </div>
          ) : (
            <Editor
              height="520px"
              defaultLanguage="python"
              theme={theme === "dark" ? "vs-dark" : "light"}
              value={fileQuery.data?.content ?? ""}
              onMount={(editor) => {
                editorRef.current = editor;
                if (targetLine) {
                  jumpToLine(targetLine);
                  onClearTargetLine();
                }
              }}
              options={{
                readOnly: true,
                domReadOnly: true,
                minimap: { enabled: false },
                fontSize: 13,
                scrollBeyondLastLine: false,
                automaticLayout: true,
              }}
            />
          )}
        </div>

        {/* AST Symbols Panel */}
        <div className="card flex flex-col p-3 lg:col-span-3">
          <div className="flex gap-1 border-b border-border pb-2">
            {(
              [
                { id: "functions", label: "Functions", icon: Code2 },
                { id: "classes", label: "Classes", icon: Box },
                { id: "imports", label: "Imports", icon: GitBranch },
              ] as const
            ).map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => setSymbolTab(id)}
                className={`flex flex-1 items-center justify-center gap-1 rounded-md px-1.5 py-1.5 text-[11px] font-medium transition ${
                  symbolTab === id
                    ? "bg-accent-soft text-accent"
                    : "text-foreground-muted hover:text-foreground"
                }`}
              >
                <Icon className="h-3 w-3" />
                {label}
              </button>
            ))}
          </div>

          {!matchingRun ? (
            <p className="p-4 text-center text-xs text-foreground-muted">
              No completed analysis run for this snapshot yet. Run analysis in the Static Analysis tab
              to inspect AST symbols.
            </p>
          ) : symbolsQuery.isLoading ? (
            <div className="flex items-center justify-center py-10 text-xs text-foreground-muted">
              <Loader2 className="mr-2 h-3.5 w-3.5 animate-spin text-accent" />
              Loading AST symbols…
            </div>
          ) : symbolTab === "functions" ? (
            <div className="mt-2.5 flex min-h-0 flex-1 flex-col space-y-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-foreground-muted" />
                <input
                  type="search"
                  className="input-field py-1.5 pl-8 text-xs"
                  placeholder="Filter functions…"
                  value={symbolSearch}
                  onChange={(e) => setSymbolSearch(e.target.value)}
                />
              </div>
              <div className="max-h-[430px] space-y-1.5 overflow-y-auto pr-0.5">
                {filteredFunctions.length === 0 ? (
                  <p className="py-6 text-center text-xs text-foreground-muted">
                    No functions found in this file.
                  </p>
                ) : (
                  filteredFunctions.map((fn) => {
                    const selected = selectedFunctionId === fn.id;
                    return (
                      <button
                        key={fn.id}
                        type="button"
                        onClick={() => {
                          setSelectedFunctionId(fn.id);
                          jumpToLine(fn.start_line);
                        }}
                        className={`w-full rounded-lg border p-2.5 text-left transition ${
                          selected
                            ? "border-accent/50 bg-accent-soft/60"
                            : "border-border bg-surface hover:border-border/80 hover:bg-surface-muted/50"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="truncate font-mono text-xs font-semibold text-foreground">
                            {fn.qualified_name}
                          </span>
                          <span
                            className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-medium ${
                              fn.cyclomatic_complexity >= 10
                                ? "bg-amber-500/20 text-amber-300"
                                : "bg-surface-muted text-foreground-muted"
                            }`}
                          >
                            CC {fn.cyclomatic_complexity}
                          </span>
                        </div>
                        <p className="mt-1 truncate font-mono text-[10px] text-foreground-muted">
                          L{fn.start_line}–L{fn.end_line} · {fn.loc} LOC · depth {fn.max_nesting_depth}
                        </p>
                        {fn.docstring && (
                          <p className="mt-1 line-clamp-2 text-[11px] text-foreground-muted">
                            {fn.docstring}
                          </p>
                        )}
                      </button>
                    );
                  })
                )}
              </div>
            </div>
          ) : symbolTab === "classes" ? (
            <div className="mt-2.5 max-h-[470px] space-y-2 overflow-y-auto">
              {(symbolsQuery.data?.classes ?? []).length === 0 ? (
                <p className="py-6 text-center text-xs text-foreground-muted">
                  No classes in this file.
                </p>
              ) : (
                symbolsQuery.data!.classes.map((cls) => (
                  <button
                    key={`${cls.name}-${cls.start_line}`}
                    type="button"
                    onClick={() => jumpToLine(cls.start_line)}
                    className="w-full rounded-lg border border-border bg-surface p-2.5 text-left hover:bg-surface-muted/50"
                  >
                    <p className="font-mono text-xs font-semibold text-foreground">{cls.name}</p>
                    {cls.bases.length > 0 && (
                      <p className="mt-0.5 font-mono text-[10px] text-foreground-muted">
                        Bases: {cls.bases.join(", ")}
                      </p>
                    )}
                    <p className="mt-1 text-[10px] text-foreground-muted">
                      L{cls.start_line}–L{cls.end_line} · {cls.method_names.length} method
                      {cls.method_names.length === 1 ? "" : "s"}
                    </p>
                  </button>
                ))
              )}
            </div>
          ) : (
            <div className="mt-2.5 max-h-[470px] space-y-1.5 overflow-y-auto">
              {(symbolsQuery.data?.imports ?? []).length === 0 ? (
                <p className="py-6 text-center text-xs text-foreground-muted">
                  No imports in this file.
                </p>
              ) : (
                symbolsQuery.data!.imports.map((imp, idx) => (
                  <button
                    key={`${imp.line}-${idx}`}
                    type="button"
                    onClick={() => jumpToLine(imp.line)}
                    className="w-full rounded-lg border border-border bg-surface p-2 text-left hover:bg-surface-muted/50"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-mono text-[11px] text-foreground">
                        {imp.module ?? "."} ({imp.names.join(", ")})
                      </span>
                      {imp.is_local_dependency && (
                        <span className="shrink-0 rounded bg-accent-soft px-1.5 py-0.5 text-[10px] text-accent">
                          local
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-[10px] text-foreground-muted">Line {imp.line}</p>
                  </button>
                ))
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
