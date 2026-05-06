import { ReactNode } from "react";
import { AppSidebar } from "./AppSidebar";
import { useFirebaseSync } from "@/hooks/useFirebase";

interface DashboardLayoutProps {
  children: ReactNode;
}

export function DashboardLayout({ children }: DashboardLayoutProps) {
  useFirebaseSync();
  return (
    <div className="flex min-h-screen w-full bg-background text-foreground">
      <AppSidebar />
      <main className="flex-1 overflow-auto">{children}</main>
    </div>
  );
}
