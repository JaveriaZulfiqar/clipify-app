import { useState } from "react";
import {
  LayoutDashboard, Wand2, Sparkles, LogOut, FileText, Mic, Film, FolderOpen, Link2, Crop, Send,
  BarChart3, LayoutTemplate, PanelLeft, Menu, Settings, Palette, Scissors,
} from "lucide-react";
import { NavLink } from "react-router-dom";
import { cn } from "@/lib/utils";
import { useAuth } from "@/context/AuthContext";
import { UserAvatar } from "@/components/UserAvatar";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";

type NavItem = { title: string; url: string; icon: typeof LayoutDashboard; end?: boolean };

// Grouped instead of one flat 11-item list — "Create" is the pipeline a
// project moves through in order, "Manage" is everything else. Dashboard
// stays outside both groups as the top-level landing point.
const NAV_SECTIONS: { title: string | null; items: NavItem[] }[] = [
  { title: null, items: [{ title: "Dashboard", url: "/", icon: LayoutDashboard, end: true }] },
  // Grouped the way the work happens: start a video, take it through the steps in order (same order as the step bar on
  // each page), then the design tools used along the way.
  {
    title: "Start",
    items: [
      { title: "Templates",      url: "/templates", icon: LayoutTemplate },
      { title: "Repurpose",      url: "/repurpose", icon: Scissors },
    ],
  },
  {
    title: "Make a video",
    items: [
      { title: "Content Studio", url: "/input",      icon: FileText },
      { title: "Script Engine",  url: "/script",     icon: Sparkles },
      { title: "Voice Studio",   url: "/voice",      icon: Mic },
      { title: "Video Assembly", url: "/video",      icon: Film },
      { title: "Export",         url: "/export",     icon: Crop },
      { title: "Publish",        url: "/publish",    icon: Send },
    ],
  },
  {
    title: "Design",
    items: [
      { title: "Thumbnail Studio", url: "/studio",   icon: Wand2 },
      { title: "Brand Kit",      url: "/brand-kit", icon: Palette },
    ],
  },
  {
    title: "Manage",
    items: [
      { title: "Analytics", url: "/analytics", icon: BarChart3 },
      { title: "Projects",  url: "/projects",  icon: FolderOpen },
      { title: "Accounts",  url: "/accounts",  icon: Link2 },
      { title: "Settings",  url: "/settings",  icon: Settings },
    ],
  },
];

function Logo({ compact }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2 min-w-0">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary">
        <Sparkles className="h-4 w-4 text-primary-foreground" />
      </div>
      {!compact && <span className="text-lg font-semibold tracking-tight truncate">CLIPIFY</span>}
    </div>
  );
}

function NavSections({ collapsed, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  return (
    <nav className="flex-1 space-y-4 overflow-y-auto p-3">
      {NAV_SECTIONS.map((section, i) => (
        <div key={section.title ?? `top-${i}`}>
          {section.title && !collapsed && (
            <p className="px-3 pb-1.5 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground/60">
              {section.title}
            </p>
          )}
          <div className="space-y-1">
            {section.items.map((item) => (
              <NavLink
                key={item.title}
                to={item.url}
                end={item.end}
                onClick={onNavigate}
                title={collapsed ? item.title : undefined}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                    collapsed && "justify-center px-0",
                    isActive
                      ? "bg-card font-semibold text-primary shadow-sm ring-1 ring-sidebar-border"
                      : "text-foreground/70 hover:bg-sidebar-accent hover:text-foreground",
                  )
                }
              >
                <item.icon className="h-4 w-4 shrink-0" />
                {!collapsed && item.title}
              </NavLink>
            ))}
          </div>
        </div>
      ))}
    </nav>
  );
}

function UserFooter({ collapsed }: { collapsed?: boolean }) {
  const { user, logout } = useAuth();
  return (
    <div className="border-t border-border p-3">
      <div className={cn("flex items-center gap-3 rounded-lg bg-secondary p-3", collapsed && "flex-col gap-2 p-2")}>
        <UserAvatar user={user} size={32} className="shrink-0" />
        {!collapsed && (
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium">{user?.name ?? "Guest"}</p>
            <p className="truncate text-xs text-muted-foreground">{user?.email ?? ""}</p>
          </div>
        )}
        <button onClick={logout} className="text-muted-foreground transition-colors hover:text-foreground" title="Logout">
          <LogOut className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}

interface AppSidebarProps {
  /** Phone navigation sheet: controlled by DashboardLayout so the bottom "More" tab opens the same menu. */
  menuOpen?: boolean;
  onMenuOpenChange?: (open: boolean) => void;
}

export function AppSidebar({ menuOpen, onMenuOpenChange }: AppSidebarProps = {}) {
  const [collapsed, setCollapsed] = useState(false);
  const [ownOpen, setOwnOpen] = useState(false);
  const mobileOpen = menuOpen ?? ownOpen;
  const setMobileOpen = onMenuOpenChange ?? setOwnOpen;

  return (
    <>
      {/* Mobile top bar — there was previously no navigation at all below the
          md breakpoint (the desktop aside is `hidden md:flex`). */}
      <div className="flex h-12 shrink-0 items-center justify-between border-b border-border bg-card px-4 pt-[env(safe-area-inset-top)] md:hidden">
        <Logo />
        <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
          <SheetTrigger asChild>
            <button className="flex h-10 w-10 items-center justify-center rounded-lg text-foreground/70 hover:bg-secondary hover:text-foreground" aria-label="Open navigation">
              <Menu className="h-5 w-5" />
            </button>
          </SheetTrigger>
          <SheetContent side="left" className="flex w-72 flex-col p-0">
            <SheetTitle className="sr-only">Navigation menu</SheetTitle>
            <div className="flex h-14 shrink-0 items-center border-b border-border px-4">
              <Logo />
            </div>
            <NavSections onNavigate={() => setMobileOpen(false)} />
            <UserFooter />
          </SheetContent>
        </Sheet>
      </div>

      {/* Desktop rail — collapsible to an icon-only strip to give page
          content more width to work with instead of stacking taller. */}
      <aside
        className={cn(
          "hidden h-full shrink-0 flex-col border-r border-sidebar-border bg-sidebar transition-[width] duration-200 md:flex",
          collapsed ? "w-[68px]" : "w-60",
        )}
      >
        <div
          className={cn(
            "flex shrink-0 items-center border-b border-border",
            // Collapsed rail is only 68px wide — the logo icon (32px) plus
            // the toggle button plus px-4/gap-2 overflowed that and the
            // button visually collided with the logo. Stacking them
            // vertically instead of forcing them into one row gives each
            // room without shrinking the logo mark.
            collapsed ? "h-auto flex-col gap-2 px-0 py-3" : "h-16 gap-2 px-4",
          )}
        >
          <Logo compact={collapsed} />
          <button
            onClick={() => setCollapsed((c) => !c)}
            className={cn(
              "flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground focus:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              !collapsed && "ml-auto",
            )}
            title={collapsed ? "Open sidebar" : "Close sidebar"}
            aria-label={collapsed ? "Open sidebar" : "Close sidebar"}
          >
            <PanelLeft size={18} />
          </button>
        </div>
        <NavSections collapsed={collapsed} />
        <UserFooter collapsed={collapsed} />
      </aside>
    </>
  );
}
