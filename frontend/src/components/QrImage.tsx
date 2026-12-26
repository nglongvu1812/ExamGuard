export function QrImage({ svg, label, className }: { svg: string; label: string; className: string }) {
  return (
    <div
      role="img"
      aria-label={label}
      className={`mx-auto [&>svg]:h-full [&>svg]:w-full ${className}`}
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
}
