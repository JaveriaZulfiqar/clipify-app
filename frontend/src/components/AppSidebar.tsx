import { LayoutDashboard, Sparkles, LogOut, FileText, Mic, Film, FolderOpen, Link2, Crop, Send, BarChart3, LayoutTemplate } from "lucide-react";
import { NavLink } from "react-router-dom";
import { cn } from "@/lib/utils";
import { useAuth } from "@/context/AuthContext";

const navItems = [
  { title: "Dashboard",      url: "/",         icon: LayoutDashboard, end: true },
  { title: "Templates",      url: "/templates", icon: LayoutTemplate },
  { title: "Content Studio", url: "/input",    icon: FileText },
  { title: "Script Engine",  url: "/script",   icon: Sparkles },
  { title: "Voice Studio",   url: "/voice",    icon: Mic },
  { title: "Video Assembly", url: "/video",    icon: Film },
  { title: "Export",         url: "/export",   icon: Crop },
  { title: "Publish",        url: "/publish",  icon: Send },
  { title: "Analytics",      url: "/analytics", icon: BarChart3 },
  { title: "Projects",       url: "/projects", icon: FolderOpen },
  { title: "Accounts",       url: "/accounts", icon: Link2 },
];

export function AppSidebar() {
  const { user, logout } = useAuth();
  return (
    <aside className="hidden md:flex w-60 shrink-0 flex-col border-r border-border bg-card">
      {/* Logo */}
      <div className="flex h-16 items-center gap-2 border-b border-border px-6">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary">
          <Sparkles className="h-4 w-4 text-primary-foreground" />
        </div>
        <span className="text-lg font-semibold tracking-tight">CLIPIFY</span>
      </div>

      {/* Nav */}
      <nav className="flex-1 space-y-1 p-3">
        {navItems.map((item) => (
          <NavLink
            key={item.title}
            to={item.url}
            end={item.end}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                isActive
                  ? "bg-primary/10 text-primary"
                  : "text-foreground/70 hover:bg-secondary hover:text-foreground"
              )
            }
          >
            <item.icon className="h-4 w-4" />
            {item.title}
          </NavLink>
        ))}
      </nav>

      {/* Footer */}
      <div className="border-t border-border p-4">
        <div className="flex items-center gap-3 rounded-lg bg-secondary p-3">
          {user?.picture ? (
            <img src={user.picture} alt={user.name} className="h-8 w-8 rounded-full" />
          ) : (
            <div className="h-8 w-8 rounded-full bg-primary/20 flex items-center justify-center text-sm font-semibold text-primary">
              {user?.name?.charAt(0) ?? "?"}
            </div>
          )}
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium truncate">{user?.name ?? "Guest"}</p>
            <p className="text-xs text-muted-foreground truncate">{user?.email ?? ""}</p>
          </div>
          <button
            onClick={logout}
            className="text-muted-foreground hover:text-foreground transition-colors"
            title="Logout"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </aside>
  );
}
