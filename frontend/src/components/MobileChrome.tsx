import { createContext, useContext } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { BarChart3, FolderOpen, LayoutDashboard, MoreHorizontal, PlusCircle } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * What the page frame shares with the pages inside it, on a phone:
 *  - `actionSlot`: an empty bar that sits just above the tab bar. PageHeader moves a page's main buttons into it, so "Generate",
 *    "Assemble", "Publish" are always under the thumb instead of stranded in a header that scrolled out of reach.
 *  - `openMenu`: opens the full navigation sheet (the "More" tab).
 */
export interface MobileChromeValue {
  actionSlot: HTMLElement | null;
  openMenu: () => void;
}

export const MobileChromeContext = createContext<MobileChromeValue>({ actionSlot: null, openMenu: () => {} });
export const useMobileChrome = () => useContext(MobileChromeContext);

// Every page of the create flow keeps "Create" lit, so the person always knows which tab they are inside.
const CREATE_PREFIXES = ["/new-project", "/input", "/script", "/voice", "/video", "/export", "/publish", "/studio", "/templates", "/brand-kit", "/repurpose", "/pipeline"];

export function isCreatePath(pathname: string): boolean {
  return CREATE_PREFIXES.some((p) => pathname === p || pathname.startsWith(p + "/"));
}

const tabClass = (active: boolean) =>
  cn(
    "relative flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 px-1 pt-1 text-[11px] font-medium transition-colors",
    "focus:outline-none focus-visible:bg-secondary",
    active ? "text-primary" : "text-muted-foreground hover:text-foreground",
  );

function ActiveDot({ active }: { active: boolean }) {
  // A short bar on the top edge, not a filled pill: readable at a glance without a second colour.
  return <span aria-hidden className={cn("absolute inset-x-5 top-0 h-0.5 rounded-full bg-primary transition-opacity", active ? "opacity-100" : "opacity-0")} />;
}

export function MobileTabBar() {
  const { pathname } = useLocation();
  const { openMenu } = useMobileChrome();
  const createActive = isCreatePath(pathname);
  return (
    <nav
      aria-label="Main"
      className="flex shrink-0 border-t border-border bg-card pb-[env(safe-area-inset-bottom)] md:hidden"
    >
      <NavLink to="/" end className={({ isActive }) => tabClass(isActive)}>
        {({ isActive }) => (<><ActiveDot active={isActive} /><LayoutDashboard size={20} /><span>Home</span></>)}
      </NavLink>
      <NavLink to="/new-project" className={() => tabClass(createActive)}>
        <ActiveDot active={createActive} /><PlusCircle size={20} /><span>Create</span>
      </NavLink>
      <NavLink to="/projects" className={({ isActive }) => tabClass(isActive)}>
        {({ isActive }) => (<><ActiveDot active={isActive} /><FolderOpen size={20} /><span>Projects</span></>)}
      </NavLink>
      <NavLink to="/analytics" className={({ isActive }) => tabClass(isActive)}>
        {({ isActive }) => (<><ActiveDot active={isActive} /><BarChart3 size={20} /><span>Analytics</span></>)}
      </NavLink>
      <button type="button" onClick={openMenu} className={tabClass(false)} aria-label="More: all pages and settings">
        <MoreHorizontal size={20} /><span>More</span>
      </button>
    </nav>
  );
}
