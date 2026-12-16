// Съёмный новогодний слой. Чтобы выключить после праздников:
// задайте VITE_NEW_YEAR_THEME=false или поменяйте значение ниже на false.
export const NEW_YEAR_THEME =
  (import.meta as { env?: Record<string, string | undefined> }).env?.VITE_NEW_YEAR_THEME !== "false";

const SNOW_GLYPHS = ["❄", "❅", "❆", "✦"] as const;
const SNOW_FLAKES = Array.from({ length: 28 }, (_, i) => ({
  id: i,
  glyph: SNOW_GLYPHS[i % SNOW_GLYPHS.length],
  size: 10 + (i % 4) * 3.5,
  left: ((i * 23) % 94) + 2,
  duration: 8.5 + (i % 6) * 2,
  delay: -(i * 1.15),
  blur: i % 3 === 0,
}));

export function NewYearSnow() {
  if (!NEW_YEAR_THEME) return null;
  return (
    <div className="ny-snow" aria-hidden="true">
      {SNOW_FLAKES.map((f) => (
        <span
          key={f.id}
          className="ny-flake"
          style={{
            fontSize: `${f.size}px`,
            left: `${f.left}%`,
            animationDuration: `${f.duration}s`,
            animationDelay: `${f.delay}s`,
            filter: f.blur ? "blur(0.8px)" : undefined,
          }}
        >
          {f.glyph}
        </span>
      ))}
    </div>
  );
}

export function NewYearSnowCap() {
  if (!NEW_YEAR_THEME) return null;
  return (
    <svg className="ny-snow-cap" viewBox="0 0 380 14" preserveAspectRatio="none" aria-hidden="true">
      <path
        d="M0 14 Q6 5 26 5 Q56 5 84 9 Q116 12 150 5 Q186 0 220 7 Q254 12 292 4 Q332 0 358 6 Q374 8 380 14 Z"
        fill="rgba(255, 254, 250, 0.94)"
      />
    </svg>
  );
}

export function NewYearGarland() {
  if (!NEW_YEAR_THEME) return null;
  return (
    <svg className="ny-garland" viewBox="0 0 420 48" fill="none" aria-hidden="true">
      <defs>
        <filter id="ny-glow-strong" x="-120%" y="-120%" width="340%" height="340%">
          <feGaussianBlur stdDeviation="4" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>
      <g strokeLinecap="round">
        <path d="M8 6 Q105 24 210 11 Q315 24 412 6" stroke="#28381c" strokeWidth="5.5" />
        <path
          d="M8 6 Q105 24 210 11 Q315 24 412 6"
          stroke="#4f6428"
          strokeWidth="2.6"
          strokeDasharray="2 5"
        />
        <g stroke="#5a6e2d" strokeWidth="1.4">
          <path d="M24 9 L18 19 M34 11 L30 22 M48 13 L42 24 M64 15 L60 26 M82 17 L76 28 M102 18 L98 29 M122 18 L119 29 M142 17 L140 28 M162 15 L160 26 M182 13 L181 24 M200 12 L200 23" />
          <path d="M220 12 L220 23 M238 13 L239 24 M258 15 L260 26 M278 17 L280 28 M298 18 L301 29 M318 18 L322 29 M338 17 L344 28 M356 15 L360 26 M372 13 L378 24 M386 11 L390 22 M396 9 L402 19" />
        </g>
        <g stroke="#919d49" strokeWidth="1.1" opacity="0.85">
          <path d="M40 12 L47 21 M74 16 L82 25 M112 18 L120 26 M152 16 L159 24 M192 12 L198 21 M230 12 L224 21 M268 16 L261 24 M308 18 L300 26 M346 16 L338 25 M380 12 L373 21" />
        </g>
      </g>
      <circle cx="56" cy="15" r="2.6" fill="#b83739" />
      <circle cx="61" cy="18" r="2.2" fill="#9e2a2b" />
      <circle cx="210" cy="13" r="2.7" fill="#b83739" />
      <circle cx="215" cy="16" r="2.1" fill="#9e2a2b" />
      <circle cx="364" cy="15" r="2.6" fill="#b83739" />
      <circle cx="359" cy="18" r="2.2" fill="#9e2a2b" />
      <g filter="url(#ny-glow-strong)">
        <circle className="ny-bulb" cx="32" cy="19" r="5" fill="#f5d07a" />
        <circle className="ny-bulb" cx="88" cy="26" r="5.5" fill="#fff1c4" />
        <circle className="ny-bulb" cx="144" cy="25" r="4.8" fill="#d94c4e" />
        <circle className="ny-bulb" cx="210" cy="21" r="6" fill="#f5d07a" />
        <circle className="ny-bulb" cx="276" cy="25" r="4.8" fill="#d94c4e" />
        <circle className="ny-bulb" cx="332" cy="26" r="5.5" fill="#fff1c4" />
        <circle className="ny-bulb" cx="388" cy="19" r="5" fill="#f5d07a" />
      </g>
    </svg>
  );
}

export function NewYearHeroDecor() {
  if (!NEW_YEAR_THEME) return null;
  return (
    <>
      <div className="ny-bokeh" aria-hidden="true">
        <span />
        <span />
        <span />
        <span />
      </div>
      <svg className="ny-branch-hero" viewBox="0 0 180 124" fill="none" aria-hidden="true">
        <g strokeLinecap="round">
          <path d="M178 8 C134 18 92 38 44 68" stroke="#536829" strokeWidth="2.4" />
          <g stroke="#919d49" strokeWidth="1.45">
            <path d="M164 11 L154 1 M162 12 L172 24" />
            <path d="M148 16 L136 4 M147 17 L158 31" />
            <path d="M132 22 L119 10 M131 23 L143 38" />
            <path d="M116 29 L102 18 M115 30 L127 46" />
            <path d="M98 37 L84 27 M97 38 L108 54" />
            <path d="M80 46 L66 37 M79 47 L89 63" />
            <path d="M62 56 L48 49 M61 57 L69 72" />
          </g>
          <g stroke="#c5d28c" strokeWidth="1" opacity="0.85">
            <path d="M155 14 L145 5 M138 19 L127 11 M122 26 L110 19 M105 34 L93 28 M87 43 L75 38 M69 53 L57 49" />
          </g>
          <path d="M136 21 C128 45 122 65 114 82" stroke="#536829" strokeWidth="1.8" />
          <g stroke="#919d49" strokeWidth="1.2">
            <path d="M131 37 L119 33 M131 38 L142 46" />
            <path d="M126 53 L114 50 M126 54 L136 62" />
            <path d="M120 68 L109 66 M120 69 L129 77" />
          </g>
        </g>
        <circle cx="135" cy="23" r="4.2" fill="#b83739" />
        <circle cx="142" cy="28" r="3.6" fill="#9e2a2b" />
        <circle cx="130" cy="30" r="3.2" fill="#c94648" />
        <circle cx="134" cy="21.5" r="1" fill="rgba(255,255,255,0.65)" />
        <line x1="94" y1="39" x2="94" y2="62" stroke="#f0cc78" strokeWidth="1" opacity="0.75" />
        <rect x="91" y="61" width="6" height="4" rx="1.5" fill="#f0cc78" />
        <defs>
          <radialGradient id="ny-mini-bauble" cx="35%" cy="30%" r="65%">
            <stop offset="0%" stopColor="#fff0c4" />
            <stop offset="50%" stopColor="#d8a84b" />
            <stop offset="100%" stopColor="#7c591c" />
          </radialGradient>
        </defs>
        <circle cx="94" cy="75" r="11" fill="url(#ny-mini-bauble)" />
        <circle cx="90" cy="71" r="2.6" fill="rgba(255,255,255,0.55)" />
      </svg>
    </>
  );
}

export function NewYearGiftIcon() {
  if (!NEW_YEAR_THEME) return null;
  return (
    <div className="free-gift-icon" aria-hidden="true">
      <svg
        width="20"
        height="20"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <rect x="3" y="8" width="18" height="4" rx="1" />
        <path d="M12 8v13" />
        <path d="M19 12v7a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-7" />
        <path d="M7.5 8a2.5 2.5 0 0 1 0-5C10 3 12 8 12 8" />
        <path d="M16.5 8a2.5 2.5 0 0 0 0-5C14 3 12 8 12 8" />
      </svg>
    </div>
  );
}

export function NewYearQrDecor() {
  if (!NEW_YEAR_THEME) return null;
  return (
    <>
      <svg className="ny-qr-corner-tl" viewBox="0 0 100 78" fill="none" aria-hidden="true">
        <g strokeLinecap="round">
          <path d="M2 4 C28 14 54 28 78 50" stroke="#65722e" strokeWidth="1.6" />
          <g stroke="#919d49" strokeWidth="1.2">
            <path d="M16 10 L24 2 M15 11 L9 21" />
            <path d="M32 18 L41 11 M31 19 L25 30" />
            <path d="M48 28 L58 22 M47 29 L42 40" />
            <path d="M64 39 L73 35 M63 40 L59 51" />
          </g>
        </g>
        <circle cx="31" cy="19" r="3" fill="#b83739" />
        <circle cx="37" cy="22" r="2.4" fill="#9e2a2b" />
      </svg>
      <svg className="ny-qr-corner-br" viewBox="0 0 100 78" fill="none" aria-hidden="true">
        <g strokeLinecap="round">
          <path d="M2 4 C28 14 54 28 78 50" stroke="#65722e" strokeWidth="1.6" />
          <g stroke="#919d49" strokeWidth="1.2">
            <path d="M16 10 L24 2 M15 11 L9 21" />
            <path d="M32 18 L41 11 M31 19 L25 30" />
            <path d="M48 28 L58 22 M47 29 L42 40" />
          </g>
        </g>
        <circle cx="31" cy="19" r="2.8" fill="#c99b43" />
      </svg>
    </>
  );
}

export function NewYearCardCorner() {
  if (!NEW_YEAR_THEME) return null;
  return (
    <svg className="ny-card-corner" viewBox="0 0 100 78" fill="none" aria-hidden="true">
      <g strokeLinecap="round">
        <path d="M98 4 C72 14 46 28 22 50" stroke="#65722e" strokeWidth="1.5" />
        <g stroke="#919d49" strokeWidth="1.15">
          <path d="M84 10 L76 2 M85 11 L91 21" />
          <path d="M68 18 L59 11 M69 19 L75 30" />
          <path d="M52 28 L42 22 M53 29 L58 40" />
          <path d="M36 39 L27 35 M37 40 L41 51" />
        </g>
      </g>
      <circle cx="69" cy="19" r="2.8" fill="#b83739" />
      <circle cx="63" cy="22" r="2.2" fill="#9e2a2b" />
    </svg>
  );
}
