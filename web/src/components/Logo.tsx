import { useId } from "react";

export function Logo({ size = 32 }: { size?: number }) {
  // Unique gradient id per instance: a hidden copy (e.g. the desktop sidebar on
  // phones) would otherwise take the shared gradient with it.
  const gradient = useId();
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="logo">
      <defs>
        <linearGradient id={gradient} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#a855f7" />
          <stop offset="1" stopColor="#6d28d9" />
        </linearGradient>
      </defs>
      <path d="M7 4.5c0-1.6 1.8-2.6 3.1-1.7l17 11.5c1.2.8 1.2 2.6 0 3.4l-17 11.5C8.8 30.1 7 29.1 7 27.5v-6l7.5-5.5L7 10.5z" fill={`url(#${gradient})`} />
    </svg>
  );
}
