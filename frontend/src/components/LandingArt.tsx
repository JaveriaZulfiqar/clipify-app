/**
 * Hand-drawn cartoon scene for the landing page: a waving phone (the video), a clapperboard (the script) and a microphone (the
 * voice) standing on a mint island, with sparkles, notes and squiggles floating around. Navy and mint like the rest of the app.
 * Purely decorative: hidden from screen readers, and the bobbing stops for people who ask their system for less motion.
 */
const NAVY = "#1e3a8a";
const INK = "#141c33";
const MINT = "#34c79a";
const MINT_SOFT = "#a7f3d0";
const SKY = "#93c5fd";
const ICE = "#dbeafe";

function Sparkle({ x, y, r, fill, delay = 0 }: { x: number; y: number; r: number; fill: string; delay?: number }) {
  const k = r * 0.28;
  return (
    <path className="cartoon-twinkle" style={{ animationDelay: `${delay}s` }} fill={fill}
      d={`M${x} ${y - r} Q${x + k} ${y - k} ${x + r} ${y} Q${x + k} ${y + k} ${x} ${y + r} Q${x - k} ${y + k} ${x - r} ${y} Q${x - k} ${y - k} ${x} ${y - r}Z`} />
  );
}

function Eye({ x, y }: { x: number; y: number }) {
  return (
    <g>
      <ellipse cx={x} cy={y} rx="7" ry="9" fill={INK} />
      <circle cx={x + 2.5} cy={y - 3} r="2.6" fill="#fff" />
    </g>
  );
}

export function LandingArt({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 520 425" className={className} aria-hidden="true" focusable="false">
      {/* Backdrop: a sky circle, a mint blob and a hill */}
      <circle cx="270" cy="200" r="170" fill={ICE} />
      <path d="M40 150 C 20 90, 90 40, 150 70 C 190 90, 170 150, 120 170 C 80 185, 50 185, 40 150Z" fill={MINT_SOFT} opacity="0.7" />
      <ellipse cx="262" cy="378" rx="250" ry="38" fill={MINT_SOFT} />
      <ellipse cx="262" cy="392" rx="200" ry="22" fill={MINT} opacity="0.5" />
      <path d="M60 372 q 6 -14 12 0 M92 378 q 5 -11 10 0 M452 370 q 6 -14 12 0 M480 378 q 5 -10 10 0" fill="none" stroke={MINT} strokeWidth="3" strokeLinecap="round" />

      {/* Squiggles and dots */}
      <path d="M455 70 q 12 -14 24 0 t 24 0" fill="none" stroke={NAVY} strokeWidth="4" strokeLinecap="round" />
      <path d="M30 255 q 10 -12 20 0 t 20 0 t 20 0" fill="none" stroke={MINT} strokeWidth="4" strokeLinecap="round" />
      <circle cx="470" cy="160" r="6" fill={SKY} />
      <circle cx="78" cy="95" r="5" fill={NAVY} />
      <circle cx="420" cy="30" r="4" fill={MINT} />

      {/* Sparkles, the same shape as the logo */}
      <Sparkle x={420} y={110} r={16} fill={MINT} />
      <Sparkle x={95} y={205} r={11} fill={NAVY} delay={0.8} />
      <Sparkle x={340} y={40} r={10} fill={SKY} delay={1.4} />
      <Sparkle x={160} y={30} r={13} fill={MINT} delay={0.4} />

      {/* Music notes from the microphone */}
      <g className="cartoon-bob-slow" fill={NAVY}>
        <path d="M455 205 v-28 l18 -5 v26" fill="none" stroke={NAVY} strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
        <ellipse cx="450" cy="206" rx="7" ry="5.5" />
        <ellipse cx="468" cy="200" rx="7" ry="5.5" />
      </g>

      {/* Clapperboard buddy (the script) */}
      <g className="cartoon-bob-slow" style={{ animationDelay: "0.6s" }}>
        <g transform="rotate(-8 105 300)">
          <rect x="52" y="262" width="104" height="78" rx="12" fill={NAVY} />
          <g transform="rotate(-14 52 262)">
            <rect x="52" y="240" width="104" height="22" rx="6" fill={INK} />
            {[0, 1, 2, 3].map((i) => <path key={i} d={`M${62 + i * 26} 240 l14 0 l-10 22 l-14 0Z`} fill="#fff" />)}
          </g>
          <circle cx="86" cy="296" r="9" fill="#fff" /><circle cx="88" cy="294" r="4" fill={INK} />
          <circle cx="122" cy="296" r="9" fill="#fff" /><circle cx="124" cy="294" r="4" fill={INK} />
          <path d="M92 318 q 12 10 24 0" fill="none" stroke="#fff" strokeWidth="4" strokeLinecap="round" />
        </g>
        <path d="M84 340 v24 M124 336 v26" stroke={INK} strokeWidth="5" strokeLinecap="round" />
        <ellipse cx="80" cy="366" rx="13" ry="7" fill={MINT} />
        <ellipse cx="128" cy="364" rx="13" ry="7" fill={MINT} />
      </g>

      {/* Microphone buddy (the voice) */}
      <g className="cartoon-bob" style={{ animationDelay: "1.1s" }}>
        <rect x="402" y="268" width="22" height="72" rx="10" fill={NAVY} />
        <circle cx="413" cy="238" r="42" fill={SKY} stroke={NAVY} strokeWidth="5" />
        <path d="M383 222 h60 M377 240 h72 M383 258 h60" stroke="#fff" strokeWidth="3" strokeLinecap="round" opacity="0.7" />
        <circle cx="399" cy="236" r="6" fill={INK} /><circle cx="401" cy="234" r="2" fill="#fff" />
        <circle cx="427" cy="236" r="6" fill={INK} /><circle cx="429" cy="234" r="2" fill="#fff" />
        <path d="M403 252 q 10 9 20 0" fill="none" stroke={INK} strokeWidth="3.5" strokeLinecap="round" />
        <path d="M402 300 q -22 -4 -30 -24" fill="none" stroke={INK} strokeWidth="5" strokeLinecap="round" />
        <circle cx="371" cy="274" r="7" fill={MINT} />
        <path d="M406 340 v22 M420 340 v22" stroke={INK} strokeWidth="5" strokeLinecap="round" />
        <ellipse cx="402" cy="364" rx="12" ry="6.5" fill={MINT} />
        <ellipse cx="425" cy="364" rx="12" ry="6.5" fill={MINT} />
      </g>

      {/* The star: a waving phone with a video on its screen */}
      <g className="cartoon-bob">
        {/* waving arm */}
        <g className="cartoon-wave">
          <path d="M196 220 q -42 -10 -52 -58" fill="none" stroke={INK} strokeWidth="7" strokeLinecap="round" />
          <circle cx="143" cy="156" r="13" fill={MINT} stroke={INK} strokeWidth="4" />
        </g>
        {/* other arm giving a thumbs up */}
        <path d="M324 236 q 34 6 42 34" fill="none" stroke={INK} strokeWidth="7" strokeLinecap="round" />
        <circle cx="368" cy="274" r="12" fill={MINT} stroke={INK} strokeWidth="4" />
        <path d="M368 262 v-12" stroke={INK} strokeWidth="5" strokeLinecap="round" />

        {/* legs and sneakers */}
        <path d="M238 336 v30 M282 336 v30" stroke={INK} strokeWidth="7" strokeLinecap="round" />
        <path d="M222 372 q 0 -12 18 -10 h6 q 6 0 6 8 v4 h-30Z" fill={MINT} stroke={INK} strokeWidth="3.5" strokeLinejoin="round" />
        <path d="M274 372 q 0 -12 18 -10 h6 q 6 0 6 8 v4 h-30Z" fill={MINT} stroke={INK} strokeWidth="3.5" strokeLinejoin="round" />

        {/* body */}
        <rect x="192" y="96" width="136" height="246" rx="30" fill={NAVY} stroke={INK} strokeWidth="5" />
        <rect x="205" y="116" width="110" height="206" rx="18" fill="#fff" />
        <rect x="244" y="103" width="32" height="6" rx="3" fill={INK} />

        {/* face on the screen */}
        <Eye x={240} y={168} />
        <Eye x={280} y={168} />
        <circle cx="226" cy="192" r="7" fill={MINT_SOFT} />
        <circle cx="294" cy="192" r="7" fill={MINT_SOFT} />
        <path d="M244 192 q 16 18 32 0" fill={INK} />
        <path d="M252 199 q 8 5 16 0" fill={MINT} />

        {/* the video playing below the face */}
        <rect x="220" y="224" width="80" height="78" rx="12" fill={ICE} />
        <circle cx="260" cy="263" r="22" fill={MINT} />
        <path d="M253 252 L272 263 L253 274Z" fill="#fff" stroke="#fff" strokeWidth="3" strokeLinejoin="round" />
        <rect x="228" y="292" width="64" height="4" rx="2" fill={SKY} />
        <rect x="228" y="292" width="38" height="4" rx="2" fill={NAVY} />
      </g>

      {/* Speech bubble */}
      <g className="cartoon-bob-slow" style={{ animationDelay: "0.3s" }}>
        <path d="M300 40 h120 a14 14 0 0 1 14 14 v28 a14 14 0 0 1 -14 14 h-82 l-16 16 l2 -16 h-24 a14 14 0 0 1 -14 -14 v-28 a14 14 0 0 1 14 -14Z"
          fill="#fff" stroke={INK} strokeWidth="4" strokeLinejoin="round" />
        <text x="360" y="74" textAnchor="middle" fontSize="17" fontWeight="800" fill={NAVY}
          style={{ fontFamily: "'Bricolage Grotesque', 'Plus Jakarta Sans', sans-serif" }}>Posted!</text>
      </g>
    </svg>
  );
}

/** A wavy edge between two bands of the landing page. */
export function Wave({ className = "", fill }: { className?: string; fill: string }) {
  return (
    <svg viewBox="0 0 1440 80" preserveAspectRatio="none" className={className} aria-hidden="true">
      <path d="M0 40 C 180 80, 360 0, 540 30 C 720 60, 900 10, 1080 36 C 1260 62, 1350 30, 1440 40 L1440 80 L0 80Z" fill={fill} />
    </svg>
  );
}
