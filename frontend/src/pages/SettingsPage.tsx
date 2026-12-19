import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Loader2, Moon, RefreshCw, Sun, XCircle } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { api } from "../lib/api";

export function SettingsPage() {
  const { user } = useAuth();
  const { theme, toggleTheme } = useTheme();

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: api.health,
    refetchOnWindowFocus: false,
  });

  const isHealthy = healthQuery.data?.status === "ok";

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Settings & System Status</h1>
        <p className="mt-1 text-sm text-foreground-muted">
          Account details, appearance preferences, and live backend health check.
        </p>
      </div>

      <section className="card p-6">
        <h2 className="text-base font-semibold">Profile</h2>
        <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-foreground-muted">Full name</dt>
            <dd className="mt-1 font-medium">{user?.full_name}</dd>
          </div>
          <div>
            <dt className="text-foreground-muted">Email</dt>
            <dd className="mt-1 font-medium">{user?.email}</dd>
          </div>
          <div>
            <dt className="text-foreground-muted">Role</dt>
            <dd className="mt-1 font-mono text-xs uppercase text-foreground-muted">{user?.role}</dd>
          </div>
          <div>
            <dt className="text-foreground-muted">Joined</dt>
            <dd className="mt-1 font-medium">
              {user ? new Date(user.created_at).toLocaleDateString() : "—"}
            </dd>
          </div>
        </dl>
      </section>

      <section className="card flex items-center justify-between gap-4 p-6">
        <div>
          <h2 className="text-base font-semibold">Appearance</h2>
          <p className="mt-1 text-sm text-foreground-muted">
            Current mode: <span className="font-medium capitalize text-foreground">{theme}</span>
          </p>
        </div>
        <button type="button" className="btn-secondary" onClick={toggleTheme}>
          {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          Switch to {theme === "dark" ? "light" : "dark"} mode
        </button>
      </section>

      <section className="card p-6">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-base font-semibold">Live API & Database Status</h2>
          <button
            type="button"
            className="btn-secondary py-1.5 text-xs"
            onClick={() => void healthQuery.refetch()}
            disabled={healthQuery.isFetching}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${healthQuery.isFetching ? "animate-spin" : ""}`} />
            Check again
          </button>
        </div>

        <div className="mt-4">
          {healthQuery.isLoading ? (
            <div className="flex items-center gap-2 text-sm text-foreground-muted">
              <Loader2 className="h-4 w-4 animate-spin text-accent" />
              Checking backend health…
            </div>
          ) : healthQuery.isError ? (
            <div className="flex items-center gap-2 text-sm text-rose-400">
              <XCircle className="h-4 w-4" />
              Backend API is unreachable.
            </div>
          ) : (
            <div className="grid gap-3 text-sm sm:grid-cols-3">
              <div className="rounded-lg border border-border bg-surface p-3.5">
                <p className="text-xs text-foreground-muted">API Status</p>
                <p className="mt-1 inline-flex items-center gap-1.5 font-medium">
                  {isHealthy ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  ) : (
                    <XCircle className="h-4 w-4 text-amber-400" />
                  )}
                  <span className="capitalize">{healthQuery.data?.status}</span>
                </p>
              </div>
              <div className="rounded-lg border border-border bg-surface p-3.5">
                <p className="text-xs text-foreground-muted">Database</p>
                <p className="mt-1 font-medium capitalize">{healthQuery.data?.database}</p>
              </div>
              <div className="rounded-lg border border-border bg-surface p-3.5">
                <p className="text-xs text-foreground-muted">Environment</p>
                <p className="mt-1 font-mono text-xs uppercase">{healthQuery.data?.environment}</p>
              </div>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
