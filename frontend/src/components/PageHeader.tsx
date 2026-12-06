import { ReactNode } from "react";
import { createPortal } from "react-dom";
import { ChevronLeft } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";
import { cn } from "@/lib/utils";
import { useIsMobile } from "@/hooks/use-mobile";
import { useMobileChrome } from "@/components/MobileChrome";

interface PageHeaderProps {
  icon: LucideIcon;
  title: string;
  subtitle?: string;
  stepper?: ReactNode;
  actions?: ReactNode;
  size?: "default" | "lg";
  back?: boolean;
}

export function PageHeader({ icon: Icon, title, subtitle, stepper, actions, size = "default", back = true }: PageHeaderProps) {
  const isLg = size === "lg";
  const navigate = useNavigate();
  const location = useLocation();
  const goBack = () => (location.key === "default" ? navigate("/") : navigate(-1));

  const isMobile = useIsMobile();
  const { actionSlot } = useMobileChrome();
  const actionsOnPhone = Boolean(actions) && isMobile;
  const phoneBar =
    actionsOnPhone && actionSlot
      ? createPortal(
          <div
            className={cn(
              "flex items-center gap-2 border-t border-border bg-card/95 px-3 py-2.5 backdrop-blur",
              "[&>a]:min-h-11 [&>a]:flex-1 [&>a]:justify-center [&>a]:text-sm",
              "[&>button]:min-h-11 [&>button]:justify-center [&>button]:text-sm [&>button:not(.shrink-0)]:flex-1",
              "[&>button.shrink-0]:h-11 [&>button.shrink-0]:w-11",
            )}
          >
            {actions}
          </div>,
          actionSlot,
        )
      : null;

  return (
    <div className="shrink-0 border-b border-border bg-background/60 backdrop-blur-md px-4 py-2.5 md:px-6 md:py-3.5">
      {phoneBar}
      <div className={cn("flex flex-wrap items-center justify-between gap-x-6", isLg && "py-1.5")}>
        <div className="flex min-w-0 items-center gap-3">
          {back && !isLg && (
            <button
              type="button"
              onClick={goBack}
              aria-label="Go back"
              title="Back"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-border text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <ChevronLeft size={18} />
            </button>
          )}
          <div
            className={cn(
              "hidden shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary sm:flex",
              isLg ? "h-12 w-12" : "h-9 w-9",
            )}
          >
            <Icon size={isLg ? 22 : 17} />
          </div>
          <div className="min-w-0">
            <h1
              className={cn(
                "truncate font-display font-bold tracking-tight bg-gradient-to-r from-primary to-accent-2 bg-clip-text text-transparent",
                isLg ? "text-2xl sm:text-3xl" : "text-xl",
              )}
            >
              {title}
            </h1>
            {subtitle && <p className={cn("truncate text-muted-foreground", isLg ? "text-sm mt-0.5" : "hidden text-xs md:block")}>{subtitle}</p>}
          </div>
        </div>

        {actions && !isMobile && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
      </div>

      {stepper && <div className="mt-2 flex justify-start md:mt-2.5 lg:justify-center">{stepper}</div>}
    </div>
  );
}
