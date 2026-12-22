import { useId } from "react";

/** The Steamy Power logo: a fan with two curls of steam, on a dark tile. */
export function SteamyLogo({ size = 72 }: { size?: number }) {
  const id = useId().replace(/\W/g, "");
  const blade = "M32 38 C27 30 31 23 39 24 C42 29 39 35 32 38 Z";
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" style={{ display: "block", flex: "none" }}>
      <defs>
        <linearGradient id={`${id}t`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#1f3444" />
          <stop offset="1" stopColor="#0b1218" />
        </linearGradient>
        <linearGradient id={`${id}s`} x1="0" y1="1" x2="0" y2="0">
          <stop offset="0" stopColor="#5ec8ff" />
          <stop offset="1" stopColor="#e6f7ff" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="62" height="62" rx="15" fill={`url(#${id}t)`} stroke="#5ec8ff" strokeOpacity=".45" strokeWidth="1.5" />
      <g fill="none" stroke={`url(#${id}s)`} strokeWidth="3" strokeLinecap="round">
        <path d="M26 17 C22 13.5 29 11.5 26 7.5" />
        <path d="M38 17 C34 13.5 41 11.5 38 7.5" />
      </g>
      <circle cx="32" cy="38" r="17.5" fill="none" stroke="#5ec8ff" strokeWidth="3" />
      {[0, 120, 240].map((a) => (
        <path key={a} d={blade} fill="#5ec8ff" transform={`rotate(${a} 32 38)`} />
      ))}
      <circle cx="32" cy="38" r="3.4" fill="#0b1218" stroke="#e6f7ff" strokeWidth="1.6" />
    </svg>
  );
}

/** The Glowy Lights logo: a shining game controller. The rays sit where Steamy
 * has its steam, so they look like a family. */
export function GlowyLogo({ size = 72 }: { size?: number }) {
  const id = useId().replace(/\W/g, "");
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" style={{ display: "block", flex: "none" }}>
      <defs>
        <linearGradient id={`${id}t`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#33244a" />
          <stop offset="1" stopColor="#110b18" />
        </linearGradient>
        <linearGradient id={`${id}r`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#a78bfa" />
          <stop offset="1" stopColor="#f472b6" />
        </linearGradient>
        <radialGradient id={`${id}g`}>
          <stop offset=".3" stopColor="#d28adf" stopOpacity=".6" />
          <stop offset="1" stopColor="#c084fc" stopOpacity="0" />
        </radialGradient>
      </defs>
      <rect x="1" y="1" width="62" height="62" rx="15" fill={`url(#${id}t)`} stroke="#c58af0" strokeOpacity=".5" strokeWidth="1.5" />
      <circle cx="32" cy="38" r="25" fill={`url(#${id}g)`} />
      <path d="M32 19 V9 M20 20.5 L15.5 12.5 M44 20.5 L48.5 12.5" stroke="#f3d3fb" strokeWidth="3.4" strokeLinecap="round" />
      <path d="M19 27 H45 C52 27 56 36 56 44 C56 51 49 53 45 47 L43 44.5 H21 L19 47 C15 53 8 51 8 44 C8 36 12 27 19 27 Z" fill={`url(#${id}r)`} />
      <g fill="#1c1228">
        <path d="M19.4 31.5h3.6v3h3v3.6h-3v3h-3.6v-3h-3v-3.6h3z" />
        <circle cx="42.5" cy="33" r="2.4" />
        <circle cx="46.8" cy="37.6" r="2.4" />
      </g>
    </svg>
  );
}

/** The Remappy Buttons logo: a game controller below two arrows that swap places. They sit where
 * Glowy has its rays and Steamy its steam, so the three look like a family. */
export function RemappyLogo({ size = 72 }: { size?: number }) {
  const id = useId().replace(/\W/g, "");
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" style={{ display: "block", flex: "none" }}>
      <defs>
        <linearGradient id={`${id}t`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#17402f" />
          <stop offset="1" stopColor="#0a1712" />
        </linearGradient>
        <linearGradient id={`${id}r`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#7cf0b0" />
          <stop offset="1" stopColor="#22b8a0" />
        </linearGradient>
        <radialGradient id={`${id}g`}>
          <stop offset=".3" stopColor="#5fe0a8" stopOpacity=".5" />
          <stop offset="1" stopColor="#34d399" stopOpacity="0" />
        </radialGradient>
      </defs>
      <rect x="1" y="1" width="62" height="62" rx="15" fill={`url(#${id}t)`} stroke="#62dfa0" strokeOpacity=".5" strokeWidth="1.5" />
      <circle cx="32" cy="38" r="25" fill={`url(#${id}g)`} />
      <path d="M20 9.5 H42 M37.6 5.2 L42.4 9.5 L37.6 13.8 M44 18.5 H22 M26.4 14.2 L21.6 18.5 L26.4 22.8" stroke="#d6fbe6" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" fill="none" />
      <path d="M19 27 H45 C52 27 56 36 56 44 C56 51 49 53 45 47 L43 44.5 H21 L19 47 C15 53 8 51 8 44 C8 36 12 27 19 27 Z" fill={`url(#${id}r)`} />
      <g fill="#0a2318">
        <path d="M19.4 31.5h3.6v3h3v3.6h-3v3h-3.6v-3h-3v-3.6h3z" />
        <circle cx="42.5" cy="33" r="2.4" />
        <circle cx="46.8" cy="37.6" r="2.4" />
      </g>
    </svg>
  );
}
