import { useEffect, useMemo } from "react";

// A short burst of balloons and confetti, shown when a video goes live.
// Pure CSS/SVG — nothing to load, and it removes itself after a few seconds.
const BALLOON_COLORS = ["#1e3a8a", "#34c79a", "#3b82f6", "#2dd4bf", "#93c5fd", "#6ee7b7"];
const CONFETTI_COLORS = ["#1e3a8a", "#34c79a", "#60a5fa", "#2dd4bf", "#bfdbfe", "#a7f3d0"];

/** `message`: the centred "Your video is live!" card; off when the caller shows its own message (PublishedPopup). */
export function Celebration({ show, onDone, message = true }: { show: boolean; onDone: () => void; message?: boolean }) {
  useEffect(() => {
    if (!show) return;
    const t = setTimeout(onDone, 6500);
    return () => clearTimeout(t);
  }, [show, onDone]);

  const balloons = useMemo(
    () => Array.from({ length: 14 }, (_, i) => ({
      left: 4 + (i * 92) / 14 + (i % 3) * 2,
      delay: (i % 7) * 0.28,
      duration: 4.2 + (i % 5) * 0.45,
      color: BALLOON_COLORS[i % BALLOON_COLORS.length],
      scale: 0.8 + (i % 4) * 0.12,
    })),
    [show],
  );
  const confetti = useMemo(
    () => Array.from({ length: 70 }, (_, i) => ({
      left: (i * 37) % 100,
      delay: (i % 12) * 0.12,
      duration: 2.6 + (i % 6) * 0.4,
      color: CONFETTI_COLORS[i % CONFETTI_COLORS.length],
      w: 6 + (i % 4) * 2,
      spin: i % 2 ? 1 : -1,
    })),
    [show],
  );

  if (!show) return null;
  return (
    <div className="pointer-events-none fixed inset-0 z-[100] overflow-hidden" aria-hidden>
      <style>{`
        @keyframes clipify-rise { from { transform: translateY(0) rotate(-4deg); opacity: 1; } 50% { transform: translateY(-60vh) rotate(5deg); } to { transform: translateY(-125vh) rotate(-3deg); opacity: 1; } }
        @keyframes clipify-fall { from { transform: translateY(-10vh) rotate(0deg); opacity: 1; } to { transform: translateY(110vh) rotate(var(--spin)); opacity: 1; } }
        @keyframes clipify-pop { 0% { transform: translate(-50%, -50%) scale(0.4); opacity: 0; } 15% { transform: translate(-50%, -50%) scale(1.05); opacity: 1; } 80% { opacity: 1; } 100% { transform: translate(-50%, -60%) scale(1); opacity: 0; } }
        @media (prefers-reduced-motion: reduce) { .clipify-fx { animation: none !important; opacity: 0; } }
      `}</style>

      {confetti.map((c, i) => (
        <span
          key={`c${i}`}
          className="clipify-fx absolute top-0 block rounded-[1px]"
          style={{
            left: `${c.left}%`, width: c.w, height: c.w * 1.6, background: c.color,
            animation: `clipify-fall ${c.duration}s ${c.delay}s linear both`,
            ["--spin" as string]: `${c.spin * 720}deg`,
          }}
        />
      ))}

      {balloons.map((b, i) => (
        <svg
          key={`b${i}`}
          className="clipify-fx absolute"
          style={{ left: `${b.left}%`, bottom: "-18vh", width: 64 * b.scale, animation: `clipify-rise ${b.duration}s ${b.delay}s ease-in both` }}
          viewBox="0 0 64 110"
        >
          <ellipse cx="32" cy="34" rx="26" ry="32" fill={b.color} />
          <ellipse cx="22" cy="22" rx="6" ry="10" fill="#fff" opacity="0.35" transform="rotate(-25 22 22)" />
          <path d="M28 66 L32 72 L36 66 Z" fill={b.color} />
          <path d="M32 72 C26 82 38 90 32 108" stroke="#64748b" strokeWidth="1.5" fill="none" />
        </svg>
      ))}

      {message && <div
        className="clipify-fx absolute left-1/2 top-1/2 rounded-2xl bg-card/95 px-8 py-5 text-center shadow-2xl ring-1 ring-border"
        style={{ animation: "clipify-pop 5.2s ease-out both" }}
      >
        <p className="text-2xl font-bold text-foreground">Your video is live!</p>
        <p className="mt-1 text-sm text-muted-foreground">Published successfully. Nice work.</p>
      </div>}
    </div>
  );
}
