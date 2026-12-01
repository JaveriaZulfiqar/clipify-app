import { ReactNode, useMemo, useState } from "react";
import { AppSidebar } from "./AppSidebar";
import { MobileChromeContext, MobileTabBar } from "./MobileChrome";
import { useFirebaseSync } from "@/hooks/useFirebase";

interface DashboardLayoutProps {
  children: ReactNode;
}

/**
 * Page frame. Desktop: a navigation rail beside the page. Phone: a slim top bar, the page, then (stacked at the bottom, inside the
 * thumb's reach) the page's action bar and a tab bar. The action bar is an empty slot until a page's PageHeader fills it, and it
 * takes no space while empty.
 */
export function DashboardLayout({ children }: DashboardLayoutProps) {
  useFirebaseSync();
  const [actionSlot, setActionSlot] = useState<HTMLElement | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const chrome = useMemo(() => ({ actionSlot, openMenu: () => setMenuOpen(true) }), [actionSlot]);

  return (
    <MobileChromeContext.Provider value={chrome}>
      <div className="flex h-dvh w-full flex-col overflow-hidden bg-background text-foreground md:flex-row">
        <AppSidebar menuOpen={menuOpen} onMenuOpenChange={setMenuOpen} />
        <main className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
          {/* Each page owns its own header/scroll split (see PageHeader): the page fills this box and scrolls inside it. */}
          <div className="relative min-h-0 flex-1 overflow-hidden">{children}</div>
          <div ref={setActionSlot} className="shrink-0 empty:hidden md:hidden" />
          <MobileTabBar />
        </main>
      </div>
    </MobileChromeContext.Provider>
  );
}
