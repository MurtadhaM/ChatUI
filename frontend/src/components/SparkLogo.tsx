interface SparkLogoProps {
  size?: number;
}

export function SparkLogo({ size = 24 }: SparkLogoProps) {
  return (
    <svg className="spark-logo" width={size} height={size} viewBox="0 0 48 48" aria-hidden="true">
      <path fill="currentColor" d="M24 1 29.7 18.3 47 24 29.7 29.7 24 47 18.3 29.7 1 24 18.3 18.3Z" />
      <path fill="var(--spark-fold)" d="M24 1V24L18.3 18.3ZM47 24H24L29.7 18.3ZM24 47V24L29.7 29.7ZM1 24H24L18.3 29.7Z" />
    </svg>
  );
}
