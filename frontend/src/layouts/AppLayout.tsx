import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { FlaskConical, LayoutDashboard, LogOut, Moon, Settings, Sun } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";

export function AppLayout() {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const navClass = ({ isActive }: { isActive: boolean }) =>
    `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
      isActive
        ? "bg-accent-soft text-accent"
        : "text-foreground-muted hover:bg-surface-muted hover:text-foreground"
    }`;

  return (
    <div className="flex min-h-screen bg-surface text-foreground">
      <aside className="hidden w-64 shrink-0 flex-col border-r border-border bg-surface-elevated md:flex">
        <div className="flex h-16 items-center gap-2.5 border-b border-border px-5">
          <Link to="/dashboard" className="flex items-center gap-2.5 font-semibold tracking-tight">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent-soft text-accent">
              <FlaskConical className="h-4.5 w-4.5" />
            </span>
            <span>TestMind AI</span>
          </Link>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          <NavLink to="/dashboard" className={navClass}>
            <LayoutDashboard className="h-4 w-4" />
            Projects & Overview
          </NavLink>
          <NavLink to="/settings" className={navClass}>
            <Settings className="h-4 w-4" />
            Settings & Status
          </NavLink>
        </nav>

        <div className="border-t border-border p-4">
          <div className="mb-3 rounded-lg bg-surface-muted/60 px-3 py-2">
            <p className="truncate text-xs font-medium text-foreground">{user?.full_name}</p>
            <p className="truncate text-xs text-foreground-muted">{user?.email}</p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={toggleTheme}
              className="btn-secondary flex-1 py-2 text-xs"
              aria-label="Toggle color theme"
            >
              {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
              {theme === "dark" ? "Light" : "Dark"}
            </button>
            <button
              type="button"
              onClick={handleLogout}
              className="btn-secondary flex-1 py-2 text-xs"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign out
            </button>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between border-b border-border bg-surface-elevated px-4 md:hidden">
          <Link to="/dashboard" className="flex items-center gap-2 font-semibold">
            <FlaskConical className="h-5 w-5 text-accent" />
            <span>TestMind AI</span>
          </Link>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={toggleTheme}
              className="rounded-lg border border-border p-2 text-foreground-muted"
              aria-label="Toggle theme"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <button
              type="button"
              onClick={handleLogout}
              className="rounded-lg border border-border p-2 text-foreground-muted"
              aria-label="Sign out"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 p-5 md:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
