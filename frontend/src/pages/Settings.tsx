import { useRef, useState } from "react";
import { Settings as SettingsIcon, Moon, Sun, Check, Upload, Palette, X, Share2, Copy, CheckCircle2, Users, ShieldCheck, Loader2 } from "lucide-react";
import { DashboardLayout } from "@/components/DashboardLayout";
import { PageHeader } from "@/components/PageHeader";
import { InstallApp } from "@/components/InstallApp";
import { useTheme, type Theme } from "@/context/ThemeContext";
import { useAuth } from "@/context/AuthContext";
import { UserAvatar } from "@/components/UserAvatar";
import { DeleteAccount } from "@/components/DeleteAccount";
import { apiFetch, apiFetchForm, apiFetchBlob } from "@/lib/apiClient";

const cardClass = "rounded-xl border border-border bg-card p-5";

const THEME_OPTIONS: { value: Theme; label: string; description: string; icon: typeof Moon; swatch: string[] }[] = [
  {
    value: "dark",
    label: "Dark",
    description: "Charcoal background, ember accent — easier on the eyes for long editing sessions.",
    icon: Moon,
    swatch: ["#0e1114", "#182028", "#f0714a", "#2fb8c4"],
  },
  {
    value: "light",
    label: "Light",
    description: "Warm off-white background — better for bright rooms and daytime use.",
    icon: Sun,
    swatch: ["#f8f4ef", "#ffffff", "#c94a24", "#1a6b70"],
  },
];

// Kept in sync with backend/app/routers/auth.py's AVATAR_COLORS — the
// backend rejects anything outside this list, so the two need to match.
const AVATAR_COLORS = [
  "#e07a5f", "#3d9a8b", "#5b7fbf", "#c9a227",
  "#9b6bb3", "#5f9e5f", "#d1667f", "#6b8f9e",
];

const INVITE_URL = "https://65.2.157.71.nip.io";
const INVITE_MESSAGE = "I've been making short-form videos with Clipify — script, voice, captions, and publishing, all from one topic. Worth a look:";

const Settings = () => {
  const { theme, setTheme } = useTheme();
  const { user, refreshUser } = useAuth();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [avatarBusy, setAvatarBusy] = useState(false);
  const [avatarError, setAvatarError] = useState("");
  const [copied, setCopied] = useState(false);
  const hasCustomAvatar = !!(user?.avatar_url || user?.avatar_color);

  // Two-factor auth setup — a QR/secret only appears after "Enable" starts
  // the flow (setup2fa), and totp_enabled (from useAuth) doesn't flip until
  // /me/2fa/verify actually confirms a code, matching the backend's own
  // "half-finished setup changes nothing" contract.
  const [twoFaStep, setTwoFaStep] = useState<"idle" | "setup" | "disable">("idle");
  const [qrUrl, setQrUrl] = useState("");
  const [secret, setSecret] = useState("");
  const [twoFaCode, setTwoFaCode] = useState("");
  const [twoFaBusy, setTwoFaBusy] = useState(false);
  const [twoFaError, setTwoFaError] = useState("");

  const startTwoFaSetup = async () => {
    setTwoFaError("");
    setTwoFaBusy(true);
    try {
      const res = await apiFetch<{ secret: string; otpauth_url: string }>("/auth/me/2fa/setup", { method: "POST" });
      setSecret(res.secret);
      const blob = await apiFetchBlob("/auth/me/2fa/qrcode");
      setQrUrl(URL.createObjectURL(blob));
      setTwoFaStep("setup");
      setTwoFaCode("");
    } catch (e: unknown) {
      setTwoFaError(e instanceof Error ? e.message : "Could not start two-factor setup");
    } finally {
      setTwoFaBusy(false);
    }
  };

  const confirmTwoFaSetup = async () => {
    if (twoFaCode.trim().length !== 6) { setTwoFaError("Enter the 6-digit code from your authenticator app."); return; }
    setTwoFaError("");
    setTwoFaBusy(true);
    try {
      const form = new FormData();
      form.append("code", twoFaCode.trim());
      await apiFetchForm("/auth/me/2fa/verify", form);
      await refreshUser();
      setTwoFaStep("idle");
    } catch (e: unknown) {
      setTwoFaError(e instanceof Error ? e.message : "That code didn't match");
    } finally {
      setTwoFaBusy(false);
    }
  };

  const confirmTwoFaDisable = async () => {
    if (twoFaCode.trim().length !== 6) { setTwoFaError("Enter the 6-digit code from your authenticator app."); return; }
    setTwoFaError("");
    setTwoFaBusy(true);
    try {
      const form = new FormData();
      form.append("code", twoFaCode.trim());
      await apiFetchForm("/auth/me/2fa/disable", form);
      await refreshUser();
      setTwoFaStep("idle");
    } catch (e: unknown) {
      setTwoFaError(e instanceof Error ? e.message : "That code didn't match");
    } finally {
      setTwoFaBusy(false);
    }
  };

  const uploadAvatar = async (file: File) => {
    setAvatarError("");
    setAvatarBusy(true);
    try {
      const form = new FormData();
      form.append("file", file);
      await apiFetchForm("/auth/me/avatar/upload", form);
      await refreshUser();
    } catch (e: unknown) {
      setAvatarError(e instanceof Error ? e.message : "Could not upload that image");
    } finally {
      setAvatarBusy(false);
    }
  };

  const chooseColor = async (color: string) => {
    setAvatarError("");
    setAvatarBusy(true);
    try {
      const form = new FormData();
      form.append("color", color);
      await apiFetchForm("/auth/me/avatar/color", form);
      await refreshUser();
    } catch (e: unknown) {
      setAvatarError(e instanceof Error ? e.message : "Could not set that color");
    } finally {
      setAvatarBusy(false);
    }
  };

  const removeAvatar = async () => {
    setAvatarError("");
    setAvatarBusy(true);
    try {
      await apiFetch("/auth/me/avatar", { method: "DELETE" });
      await refreshUser();
    } catch (e: unknown) {
      setAvatarError(e instanceof Error ? e.message : "Could not remove the avatar");
    } finally {
      setAvatarBusy(false);
    }
  };

  const share = async () => {
    if (navigator.share) {
      try {
        await navigator.share({ title: "Clipify", text: INVITE_MESSAGE, url: INVITE_URL });
        return;
      } catch {
        // user canceled the native share sheet — fall through to copy as a backup, not an error
      }
    }
    copyLink();
  };

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(`${INVITE_MESSAGE} ${INVITE_URL}`);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // clipboard permission denied — the link is still visible to select/copy by hand
    }
  };

  return (
    <DashboardLayout>
      <div className="flex h-full flex-col">
        <PageHeader icon={SettingsIcon} title="Settings" subtitle="Appearance and account preferences" />

        <div className="flex-1 overflow-y-auto px-6 py-5 animate-in fade-in slide-in-from-bottom-1 duration-300">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 max-w-4xl">
            <div className={cardClass}>
              <h2 className="text-sm font-semibold mb-1">Theme</h2>
              <p className="text-xs text-muted-foreground mb-4">Choose how Clipify looks on this device. Takes effect immediately.</p>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {THEME_OPTIONS.map((opt) => {
                  const Icon = opt.icon;
                  const selected = theme === opt.value;
                  return (
                    <button
                      key={opt.value}
                      onClick={() => setTheme(opt.value)}
                      className={`relative flex flex-col gap-3 rounded-xl border p-4 text-left transition-colors
                        ${selected ? "border-primary bg-primary/5" : "border-border hover:border-primary/40"}`}
                    >
                      {selected && (
                        <span className="absolute top-3 right-3 flex h-5 w-5 items-center justify-center rounded-full bg-primary text-primary-foreground">
                          <Check size={12} />
                        </span>
                      )}
                      <div className="flex items-center gap-2">
                        <Icon size={15} className={selected ? "text-primary" : "text-muted-foreground"} />
                        <span className="text-sm font-medium">{opt.label}</span>
                      </div>
                      <div className="flex overflow-hidden rounded-lg border border-border/60 h-10">
                        {opt.swatch.map((c, i) => (
                          <span key={i} className="flex-1" style={{ backgroundColor: c }} />
                        ))}
                      </div>
                      <p className="text-[11px] text-muted-foreground leading-relaxed">{opt.description}</p>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className={cardClass}>
              <h2 className="text-sm font-semibold mb-4">Account</h2>
              <div className="flex items-center gap-3 mb-4">
                <UserAvatar user={user} size={52} />
                <div className="min-w-0">
                  <p className="text-sm font-medium truncate">{user?.name ?? "Guest"}</p>
                  <p className="text-xs text-muted-foreground truncate">{user?.email ?? ""}</p>
                </div>
              </div>

              <p className="text-xs font-medium text-foreground mb-2">Profile picture</p>
              <div className="flex flex-wrap items-center gap-2 mb-2">
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => { const f = e.target.files?.[0]; if (f) uploadAvatar(f); e.target.value = ""; }}
                />
                <button
                  onClick={() => fileInputRef.current?.click()}
                  disabled={avatarBusy}
                  className="flex items-center gap-1.5 rounded-lg bg-secondary px-3 py-1.5 text-xs font-medium text-foreground hover:bg-secondary/80 disabled:opacity-50"
                >
                  <Upload size={12} /> Upload from gallery
                </button>
                {hasCustomAvatar && (
                  <button
                    onClick={removeAvatar}
                    disabled={avatarBusy}
                    className="flex items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-xs font-medium text-muted-foreground hover:text-foreground disabled:opacity-50"
                  >
                    <X size={12} /> Remove, use Google photo
                  </button>
                )}
              </div>
              <div className="flex items-center gap-1.5 mb-1">
                <Palette size={11} className="text-muted-foreground" />
                <span className="text-[11px] text-muted-foreground">Or pick a plain color avatar</span>
              </div>
              <div className="flex flex-wrap gap-2 mb-3">
                {AVATAR_COLORS.map((c) => (
                  <button
                    key={c}
                    onClick={() => chooseColor(c)}
                    disabled={avatarBusy}
                    title={c}
                    style={{ backgroundColor: c }}
                    className={`h-6 w-6 rounded-full transition-transform hover:scale-110 disabled:opacity-50
                      ${user?.avatar_color === c ? "ring-2 ring-offset-2 ring-offset-card ring-primary" : ""}`}
                  />
                ))}
              </div>
              {avatarError && <p className="mb-3 text-xs text-red-400">{avatarError}</p>}

              <p className="text-xs text-muted-foreground border-t border-border pt-3">
                Script style, voice, and language defaults are set from the Preferences panel on the Dashboard.
                Connected publishing accounts live under Accounts in the sidebar.
              </p>
            </div>

            <InstallApp />

            <div className={cardClass}>
              <div className="flex items-center gap-2 mb-1">
                <Users size={14} className="text-primary" />
                <h2 className="text-sm font-semibold">Invite friends</h2>
              </div>
              <p className="text-xs text-muted-foreground mb-4">Know someone who'd want faster short-form video? Send them the link.</p>
              <div className="flex items-center gap-2 rounded-lg border border-border bg-background px-3 py-2 mb-3">
                <span className="flex-1 truncate text-xs text-muted-foreground">{INVITE_URL}</span>
                <button onClick={copyLink} title="Copy link" className="shrink-0 text-muted-foreground hover:text-primary">
                  {copied ? <CheckCircle2 size={14} className="text-primary" /> : <Copy size={14} />}
                </button>
              </div>
              <button
                onClick={share}
                className="flex items-center justify-center gap-2 w-full rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all"
              >
                <Share2 size={14} /> Share Clipify
              </button>
            </div>

            <div className={cardClass}>
              <div className="flex items-center justify-between mb-1">
                <div className="flex items-center gap-2">
                  <ShieldCheck size={14} className="text-primary" />
                  <h2 className="text-sm font-semibold">Two-Factor Authentication</h2>
                </div>
                <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${user?.totp_enabled ? "bg-primary/10 text-primary" : "bg-secondary text-muted-foreground"}`}>
                  {user?.totp_enabled ? "Enabled" : "Disabled"}
                </span>
              </div>
              <p className="text-xs text-muted-foreground mb-4">
                Ask for a 6-digit code from an authenticator app (Google Authenticator, Authy, etc.) after Google sign-in.
              </p>

              {twoFaStep === "idle" && (
                user?.totp_enabled ? (
                  <button
                    onClick={() => { setTwoFaStep("disable"); setTwoFaCode(""); setTwoFaError(""); }}
                    className="rounded-lg border border-border px-3 py-1.5 text-xs font-medium text-muted-foreground hover:text-foreground"
                  >
                    Turn off
                  </button>
                ) : (
                  <button
                    onClick={startTwoFaSetup}
                    disabled={twoFaBusy}
                    className="flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-primary-foreground hover:brightness-110 disabled:opacity-50"
                  >
                    {twoFaBusy ? <Loader2 size={12} className="animate-spin" /> : <ShieldCheck size={12} />} Enable
                  </button>
                )
              )}

              {twoFaStep === "setup" && (
                <div>
                  <p className="text-xs text-foreground mb-2">Scan this with your authenticator app:</p>
                  <div className="flex items-start gap-3 mb-3">
                    {qrUrl && <img src={qrUrl} alt="Two-factor QR code" className="h-28 w-28 rounded-lg border border-border" />}
                    <div className="min-w-0">
                      <p className="text-[11px] text-muted-foreground mb-1">Can't scan? Enter this key manually:</p>
                      <code className="block break-all rounded bg-secondary px-2 py-1 text-[10px] text-foreground">{secret}</code>
                    </div>
                  </div>
                  <input
                    value={twoFaCode}
                    onChange={(e) => setTwoFaCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                    placeholder="6-digit code"
                    inputMode="numeric"
                    className="w-full rounded-lg border border-border bg-background px-3 py-2 text-center text-sm tracking-[0.3em] text-foreground focus:outline-none focus:ring-2 focus:ring-primary mb-2"
                  />
                  <div className="flex gap-2">
                    <button
                      onClick={confirmTwoFaSetup}
                      disabled={twoFaBusy}
                      className="flex-1 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-primary-foreground hover:brightness-110 disabled:opacity-50"
                    >
                      Confirm
                    </button>
                    <button onClick={() => setTwoFaStep("idle")} className="rounded-lg border border-border px-3 py-1.5 text-xs text-muted-foreground hover:text-foreground">
                      Cancel
                    </button>
                  </div>
                </div>
              )}

              {twoFaStep === "disable" && (
                <div>
                  <p className="text-xs text-foreground mb-2">Enter a code to confirm turning this off:</p>
                  <input
                    value={twoFaCode}
                    onChange={(e) => setTwoFaCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                    placeholder="6-digit code"
                    inputMode="numeric"
                    className="w-full rounded-lg border border-border bg-background px-3 py-2 text-center text-sm tracking-[0.3em] text-foreground focus:outline-none focus:ring-2 focus:ring-primary mb-2"
                  />
                  <div className="flex gap-2">
                    <button
                      onClick={confirmTwoFaDisable}
                      disabled={twoFaBusy}
                      className="flex-1 rounded-lg bg-destructive px-3 py-1.5 text-xs font-semibold text-destructive-foreground hover:brightness-110 disabled:opacity-50"
                    >
                      Turn off
                    </button>
                    <button onClick={() => setTwoFaStep("idle")} className="rounded-lg border border-border px-3 py-1.5 text-xs text-muted-foreground hover:text-foreground">
                      Cancel
                    </button>
                  </div>
                </div>
              )}
              {twoFaError && <p className="mt-2 text-xs text-red-400">{twoFaError}</p>}
            </div>

            <DeleteAccount className={`${cardClass} lg:col-span-2`} />
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};

export default Settings;
