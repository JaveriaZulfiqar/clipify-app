import { ReactNode } from "react";
import { AppSidebar } from "./AppSidebar";
import { useFirebaseSync } from "@/hooks/useFirebase";

interface DashboardLayoutProps {
  children: ReactNode;
}

export function DashboardLayout({ children }: DashboardLayoutProps) {
  useFirebaseSync();
  return (
    <div className="flex h-dvh w-full flex-col overflow-hidden bg-background text-foreground md:flex-row">
      <AppSidebar />
      {/* h-full + overflow-hidden here, not on a wrapper inside — each page
          owns its own header/scroll split (see PageHeader) so the primary
          action and above-the-fold content land inside one viewport instead
          of the whole page growing with its content. */}
      <main className="min-h-0 min-w-0 flex-1 overflow-hidden pb-[env(safe-area-inset-bottom)]">{children}</main>
    </div>
  );
}
