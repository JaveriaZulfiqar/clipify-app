import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ShieldCheck, Loader2 } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { API_BASE_URL } from "@/lib/apiClient";

// Second step of sign-in for an account with 2FA enabled — Google auth
// already succeeded (that's how we got here with a pending token in the
// URL); this exchanges that pending token + a 6-digit code for the real
// access token via /auth/2fa/login-verify. Uses a raw fetch (not apiFetch)
// deliberately: apiFetch always reads the token already in localStorage,
// but the pending token here isn't stored there — it's only in this URL,
// exactly because it must NOT be usable as a normal session token.
const VerifyTwoFactor = () => {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [pendingToken, setPendingToken] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const token = params.get("token");
    if (!token) { navigate("/login", { replace: true }); return; }
    setPendingToken(token);
  }, [navigate]);

  const verify = async () => {
    if (code.trim().length !== 6) { setError("Enter the 6-digit code from your authenticator app."); return; }
    setError("");
    setLoading(true);
    try {
      const form = new FormData();
      form.append("code", code.trim());
      const res = await fetch(`${API_BASE_URL}/auth/2fa/login-verify`, {
        method: "POST",
        headers: { Authorization: `Bearer ${pendingToken}`, Accept: "application/json" },
        body: form,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "That code didn't match");
      }
      const { access_token } = await res.json();
      login(access_token);
      navigate("/", { replace: true });
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not verify that code");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background flex items-center justify-center px-4">
      <div className="w-full max-w-sm text-center">
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-primary/10 text-primary">
          <ShieldCheck size={22} />
        </div>
        <h1 className="text-lg font-semibold text-foreground mb-1">Two-factor verification</h1>
        <p className="text-sm text-muted-foreground mb-6">Enter the 6-digit code from your authenticator app.</p>
        <input
          value={code}
          onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
          onKeyDown={(e) => e.key === "Enter" && verify()}
          inputMode="numeric"
          autoFocus
          placeholder="000000"
          className="w-full rounded-lg border border-border bg-card px-3 py-3 text-center text-2xl tracking-[0.5em] text-foreground placeholder:text-muted-foreground/40 focus:outline-none focus:ring-2 focus:ring-primary"
        />
        {error && <p className="mt-3 text-xs text-red-400">{error}</p>}
        <button
          onClick={verify}
          disabled={loading}
          className="mt-4 w-full flex items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:brightness-110 active:scale-95 transition-all disabled:opacity-50"
        >
          {loading ? <><Loader2 size={14} className="animate-spin" /> Verifying…</> : "Verify"}
        </button>
      </div>
    </div>
  );
};

export default VerifyTwoFactor;
