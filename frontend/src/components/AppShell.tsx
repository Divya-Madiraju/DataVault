import { useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { NavLink, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  BookOpen,
  Database,
  GitBranch,
  HardDrive,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Settings,
  ShieldCheck,
  Sparkles,
  Sun,
  Upload,
  Workflow,
  X,
} from "lucide-react";
import { useAuth } from "@/features/auth/AuthContext";
import { NotificationCenter } from "@/components/NotificationCenter";
import { Button } from "@/components/ui";
import { useToast } from "@/components/toastContext";
import { cn } from "@/utils/format";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, perm: "dataset:view" },
  { to: "/datasets", label: "Datasets", icon: Database, perm: "dataset:view" },
  { to: "/upload", label: "Upload", icon: Upload, perm: "dataset:upload" },
  { to: "/catalog", label: "Data Catalog", icon: BookOpen, perm: "dataset:view" },
  { to: "/validation", label: "Validation", icon: ShieldCheck, perm: "dataset:view" },
  { to: "/quality", label: "Data Quality", icon: Activity, perm: "dataset:view" },
  { to: "/analytics", label: "Analytics", icon: BarChart3, perm: "analytics:view" },
  { to: "/pipelines", label: "ETL Pipelines", icon: Workflow, perm: "dataset:view" },
  { to: "/lineage", label: "Lineage", icon: GitBranch, perm: "dataset:view" },
  { to: "/intelligence", label: "AI Intelligence", icon: Sparkles, perm: "intelligence:use" },
  { to: "/admin", label: "Administration", icon: Settings, perm: "user:manage" },
  { to: "/storage", label: "Storage & Usage", icon: HardDrive, perm: "dataset:view" },
];

export function AppShell({ children }: { children: ReactNode }) {
  const { me, hasPermission, logout, switchOrg } = useAuth();
  const qc = useQueryClient();
  const { notify } = useToast();
  const navigate = useNavigate();
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleOrgSwitch = async (orgId: string) => {
    await switchOrg(orgId);
    qc.clear();
    notify("Switched active organization workspace.", "info");
    navigate("/");
  };

  const toggleTheme = () => {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const visibleNav = NAV_ITEMS.filter((i) => hasPermission(i.perm));

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2.5 px-5 py-4 border-b">
        <div className="flex h-8 w-8 items-center justify-center rounded-md bg-primary text-primary-foreground font-bold text-sm">
          DV
        </div>
        <div>
          <div className="text-sm font-bold leading-tight">DataVault</div>
          <div className="text-[11px] text-muted-foreground truncate max-w-[140px]">
            {me?.organization?.name ?? "Enterprise"}
          </div>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto p-3 space-y-1" aria-label="Main navigation">
        {visibleNav.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition",
                  isActive
                    ? "bg-primary/10 text-primary"
                    : "text-muted-foreground hover:bg-accent hover:text-foreground",
                )
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="border-t p-3 space-y-2">
        <NavLink
          to="/settings"
          onClick={() => setMobileOpen(false)}
          className="block rounded-md px-3 py-2 hover:bg-accent transition"
        >
          <div className="text-xs font-semibold truncate">{me?.user.full_name}</div>
          <div className="text-[11px] text-muted-foreground truncate">
            {me?.role?.replace("_", " ")} • {me?.user.email}
          </div>
        </NavLink>
        <Button variant="ghost" size="sm" className="w-full justify-start" onClick={handleLogout}>
          <LogOut className="h-4 w-4" />
          Sign out
        </Button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-background text-foreground">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-xs focus:font-semibold focus:text-primary-foreground focus:outline-none focus:ring-2 focus:ring-ring"
      >
        Skip to main content
      </a>
      {/* Desktop sidebar */}
      <aside className="hidden lg:flex w-60 flex-col border-r bg-card shrink-0">
        {sidebarContent}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64 bg-card border-r shadow-xl">{sidebarContent}</div>
          <button
            className="flex-1 bg-black/40"
            aria-label="Close navigation"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      ) : null}

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b bg-card px-4 lg:px-6 flex items-center justify-between gap-4 shrink-0">
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="sm"
              className="lg:hidden"
              onClick={() => setMobileOpen((v) => !v)}
              aria-label="Toggle menu"
              aria-expanded={mobileOpen}
            >
              {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </Button>
            <span className="text-xs font-medium text-muted-foreground hidden sm:inline">
              Enterprise Data Management, Governance &amp; Analytics
            </span>
          </div>
          <div className="flex items-center gap-2">
            {me && me.organizations.length > 1 ? (
              <select
                aria-label="Switch organization"
                value={me.organization?.id ?? ""}
                onChange={(e) => void handleOrgSwitch(e.target.value)}
                className="h-8 rounded-md border border-input bg-background px-2 text-xs"
              >
                {me.organizations.map((org) => (
                  <option key={org.id} value={org.id}>
                    {org.name} ({org.role?.replace("_", " ") ?? "member"})
                  </option>
                ))}
              </select>
            ) : null}
            <NotificationCenter />
            <Button
              variant="outline"
              size="sm"
              onClick={toggleTheme}
              aria-label="Toggle color theme"
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </Button>
          </div>
        </header>
        <main id="main-content" tabIndex={-1} className="flex-1 overflow-y-auto p-4 lg:p-6 focus:outline-none">
          {children}
        </main>
      </div>
    </div>
  );
}
