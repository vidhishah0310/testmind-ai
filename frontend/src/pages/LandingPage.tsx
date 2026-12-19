import { Link } from "react-router-dom";
import { ArrowRight, FlaskConical, Lock, Moon, ShieldCheck, Sun, Terminal } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";

const PRINCIPLES = [
  {
    icon: ShieldCheck,
    title: "Evidence Over Speculation",
    body: "Static findings, confirmed execution failures, mutation outcomes, and AI hypotheses remain strictly separated.",
  },
  {
    icon: Lock,
    title: "Immutable Source & Safe Isolation",
    body: "Every uploaded version is preserved immutably. Untrusted code execution is architected for isolated Docker workers, never the API server.",
  },
  {
    icon: Terminal,
    title: "Reproducible Research Lab",
    body: "Compare manual, conventional/Hypothesis, and AI-generated tests with versioned prompts, metadata, and honest negative outcomes.",
  },
];

export function LandingPage() {
  const { user } = useAuth();
  const { theme, toggleTheme } = useTheme();

  return (
    <div className="min-h-screen bg-surface text-foreground">
      <header className="border-b border-border/80 bg-surface-elevated/80 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5">
          <div className="flex items-center gap-2.5 font-semibold tracking-tight">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent-soft text-accent">
              <FlaskConical className="h-4.5 w-4.5" />
            </span>
            <span>TestMind AI</span>
            <span className="rounded-full border border-border px-2 py-0.5 text-[11px] font-medium text-foreground-muted">
              Phase 1
            </span>
          </div>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={toggleTheme}
              className="rounded-lg border border-border p-2 text-foreground-muted hover:text-foreground"
              aria-label="Toggle color theme"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            {user ? (
              <Link to="/dashboard" className="btn-primary py-2">
                Open Dashboard
              </Link>
            ) : (
              <>
                <Link to="/login" className="btn-secondary py-2">
                  Sign in
                </Link>
                <Link to="/register" className="btn-primary py-2">
                  Create account
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-5 py-16 md:py-24">
        <div className="max-w-3xl">
          <p className="inline-flex items-center gap-2 rounded-full border border-accent/30 bg-accent-soft px-3 py-1 text-xs font-medium text-accent">
            Research-Grade Autonomous Testing Platform
          </p>
          <h1 className="mt-5 text-4xl font-bold tracking-tight text-foreground md:text-5xl">
            Evidence-backed software testing intelligence.
          </h1>
          <p className="mt-5 text-lg leading-relaxed text-foreground-muted">
            TestMind AI is a full-stack testing laboratory for analyzing Python code, generating
            validated pytest suites, evaluating coverage and mutation scores, proposing
            human-approved self-healing patches, and benchmarking AI testing reliability.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to={user ? "/dashboard" : "/register"} className="btn-primary px-6 py-3">
              {user ? "Go to your projects" : "Get started"}
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link to="/login" className="btn-secondary px-6 py-3">
              Sign in to workspace
            </Link>
          </div>
        </div>

        <section className="mt-20 grid gap-5 md:grid-cols-3">
          {PRINCIPLES.map(({ icon: Icon, title, body }) => (
            <div key={title} className="card p-6">
              <span className="inline-flex h-10 w-10 items-center justify-center rounded-lg bg-accent-soft text-accent">
                <Icon className="h-5 w-5" />
              </span>
              <h2 className="mt-4 text-base font-semibold text-foreground">{title}</h2>
              <p className="mt-2 text-sm leading-relaxed text-foreground-muted">{body}</p>
            </div>
          ))}
        </section>
      </main>
    </div>
  );
}
