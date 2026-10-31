import { useEffect, useState } from "react";
import { CheckCircle2, Download, Share, SquarePlus, Smartphone } from "lucide-react";

// Chrome and Edge on Android fire this event when the site can be installed; it has no standard TypeScript type yet.
interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

function isStandalone(): boolean {
  return window.matchMedia("(display-mode: standalone)").matches || (navigator as Navigator & { standalone?: boolean }).standalone === true;
}

function isIos(): boolean {
  const ua = navigator.userAgent;
  // iPadOS 13+ reports itself as a Mac but has a touch screen.
  return /iPhone|iPad|iPod/.test(ua) || (ua.includes("Mac") && navigator.maxTouchPoints > 1);
}

/** Lets a person put Clipify on their phone's home screen: a real button on Android, step-by-step on iPhone and iPad. */
export function InstallApp({ className = "" }: { className?: string }) {
  const [installed, setInstalled] = useState(false);
  const [promptEvent, setPromptEvent] = useState<BeforeInstallPromptEvent | null>(null);
  const [ios, setIos] = useState(false);

  useEffect(() => {
    setInstalled(isStandalone());
    setIos(isIos());
    const onPrompt = (e: Event) => { e.preventDefault(); setPromptEvent(e as BeforeInstallPromptEvent); };
    const onInstalled = () => { setInstalled(true); setPromptEvent(null); };
    window.addEventListener("beforeinstallprompt", onPrompt);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onPrompt);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  const install = async () => {
    if (!promptEvent) return;
    await promptEvent.prompt();
    const { outcome } = await promptEvent.userChoice;
    if (outcome === "accepted") setInstalled(true);
    setPromptEvent(null);
  };

  return (
    <div className={`rounded-xl border border-border bg-card p-5 ${className}`}>
      <div className="flex items-center gap-2 mb-1">
        <Smartphone size={14} className="text-primary" />
        <h2 className="text-sm font-semibold">Use Clipify on your phone</h2>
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
      ) : (
        <p className="text-xs text-muted-foreground">
          On Android, open this site in Chrome and choose <strong>Install app</strong> from the menu. On iPhone, use Safari's Share button, then Add to Home Screen.
        </p>
      )}
    </div>
  );
}
