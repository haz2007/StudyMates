type LogoProps = { className?: string };

/** Horizontal logo: mark + "StudyMates" wordmark. Source of truth: brand/logo-horizontal.svg */
export function Logo({ className }: LogoProps) {
  return (
    <svg
      viewBox="0 0 420 100"
      role="img"
      aria-label="StudyMates"
      className={className}
    >
      <g transform="scale(1.3158) translate(-12 -14.5)">
        <circle cx="36" cy="30" r="11" className="fill-brand-500" />
        <circle cx="64" cy="30" r="11" className="fill-accent-500" />
        <path
          d="M50 54 C42 48 28 46 16 48 L16 80 C28 78 42 80 50 86 Z"
          className="fill-brand-500"
        />
        <path
          d="M50 54 C58 48 72 46 84 48 L84 80 C72 78 58 80 50 86 Z"
          className="fill-accent-500"
        />
      </g>
      <text
        x="112"
        y="68"
        fontFamily="Nunito, ui-sans-serif, sans-serif"
        fontWeight="900"
        fontSize="52"
        letterSpacing="-0.5"
        className="fill-ink"
      >
        Study<tspan className="fill-brand-500">Mates</tspan>
      </text>
    </svg>
  );
}
