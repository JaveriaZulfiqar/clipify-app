import { useEffect, useState } from "react";
import { CheckCircle2, Download, Share, SquarePlus, Smartphone } from "lucide-react";
import { clearInstallPrompt, getInstallPrompt, onInstallChange, wasInstalled, type BeforeInstallPromptEvent } from "@/lib/installPrompt";

function isStandalone(): boolean {
  return window.matchMedia("(display-mode: standalone)").matches || (navigator as Navigator & { standalone?: boolean }).standalone === true;
}

function isIos(): boolean {
  const ua = navigator.userAgent;
  return /iPhone|iPad|iPod/.test(ua) || (ua.includes("Mac") && navigator.maxTouchPoints > 1);
}

function isMacSafari(): boolean {
  const ua = navigator.userAgent;
  return ua.includes("Mac") && ua.includes("Safari") && !/Chrome|Chromium|Edg|Firefox/.test(ua) && navigator.maxTouchPoints <= 1;
}

function isMobile(): boolean {
  return /Android|iPhone|iPad|iPod|Mobile/.test(navigator.userAgent);
}

export function InstallApp({ className = "" }: { className?: string }) {
  const [installed, setInstalled] = useState(false);
  const [promptEvent, setPromptEvent] = useState<BeforeInstallPromptEvent | null>(null);
  const [ios, setIos] = useState(false);

  useEffect(() => {
    setIos(isIos());
    const sync = () => {
      setInstalled(isStandalone() || wasInstalled());
      setPromptEvent(getInstallPrompt());
    };
    sync();
    return onInstallChange(sync);
  }, []);

  const install = async () => {
    if (!promptEvent) return;
    await promptEvent.prompt();
    const { outcome } = await promptEvent.userChoice;
    if (outcome === "accepted") setInstalled(true);
    clearInstallPrompt();
  };

  return (
    <div className={`rounded-xl border border-border bg-card p-5 ${className}`}>
      <div className="flex items-center gap-2 mb-1">
        <Smartphone size={14} className="text-primary" />
        <h2 className="text-sm font-semibold">Install Clipify as an app</h2>
      </div>
      {installed ? (
        <p className="flex items-center gap-2 text-xs text-muted-foreground">
          <CheckCircle2 size={14} className="text-primary" /> Clipify is installed on this device.
        </p>
      ) : promptEvent ? (
        <>
          <p className="text-xs text-muted-foreground mb-4">Add Clipify to your home screen. It opens full screen like an app, with no browser bar.</p>
          <button
            onClick={install}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:brightness-110"
          >
            <Download size={14} /> Install Clipify
          </button>
        </>
      ) : ios ? (
        <>
          <p className="text-xs text-muted-foreground mb-3">On iPhone and iPad, open this page in <strong>Safari</strong>, then:</p>
          <ol className="space-y-2 text-xs text-foreground">
            <li className="flex items-center gap-2"><Share size={14} className="shrink-0 text-primary" /> Tap the <strong>Share</strong> button.</li>
            <li className="flex items-center gap-2"><SquarePlus size={14} className="shrink-0 text-primary" /> Tap <strong>Add to Home Screen</strong>.</li>
            <li className="flex items-center gap-2"><CheckCircle2 size={14} className="shrink-0 text-primary" /> Tap <strong>Add</strong>. Clipify now opens like an app.</li>
          </ol>
        </>
      ) : isMacSafari() ? (
        <p className="text-xs text-muted-foreground">
          In Safari on a Mac, open the <strong>File</strong> menu and choose <strong>Add to Dock</strong>. Clipify then opens in its own window.
        </p>
      ) : isMobile() ? (
        <p className="text-xs text-muted-foreground">
          On Android, open this site in <strong>Chrome</strong>, tap the <strong>⋮</strong> menu and choose <strong>Install app</strong> (or <strong>Add to Home screen</strong>).
        </p>
      ) : (
        <p className="text-xs text-muted-foreground">
          In <strong>Chrome</strong> or <strong>Edge</strong>, click the install icon at the right end of the address bar, or open the <strong>⋮</strong> menu and choose <strong>Cast, save and share → Install page as app</strong>. Firefox cannot install sites as apps.
        </p>
      )}
    </div>
  );
}
