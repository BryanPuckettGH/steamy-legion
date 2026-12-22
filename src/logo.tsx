import { useId } from "react";

/** The Steamy Legion logo: a fan with two curls of steam, on a dark tile. */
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
