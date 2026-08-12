/**
 * Inline placeholder images.
 *
 * Mock data must not depend on the network. An external placeholder service
 * made every card render an empty image box: the desktop variant (1440x810)
 * did not respond within 20 seconds, and the mobile one took over 6. These
 * data URIs render instantly, work offline, and are deterministic in tests.
 */

export type Viewport = "mobile" | "tablet" | "desktop";

const SIZES: Record<Viewport, { width: number; height: number }> = {
  mobile: { width: 640, height: 360 },
  tablet: { width: 1023, height: 576 },
  desktop: { width: 1440, height: 810 },
};

/** Deterministic hue per label, so a given car keeps one colour everywhere. */
function hueFor(label: string): number {
  let hash = 0;
  for (let index = 0; index < label.length; index += 1) {
    hash = (hash * 31 + label.charCodeAt(index)) % 360;
  }
  return hash;
}

/**
 * Build an SVG data URI for one viewport.
 *
 * @param label Text drawn on the image, e.g. "Toyota Camry".
 * @param viewport Which size to generate.
 */
export function placeholderImage(label: string, viewport: Viewport): string {
  const { width, height } = SIZES[viewport];
  const hue = hueFor(label);
  const fontSize = Math.round(width / 16);

  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="hsl(${hue} 62% 58%)"/>
      <stop offset="100%" stop-color="hsl(${(hue + 40) % 360} 58% 38%)"/>
    </linearGradient>
  </defs>
  <rect width="${width}" height="${height}" fill="url(#g)"/>
  <text x="50%" y="50%" fill="#ffffff" font-family="system-ui, sans-serif" font-size="${fontSize}" font-weight="600" text-anchor="middle" dominant-baseline="middle">${escapeXml(label)}</text>
</svg>`;

  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

/** All three viewport variants for a label. */
export function placeholderImageSet(label: string) {
  return {
    mobile: placeholderImage(label, "mobile"),
    tablet: placeholderImage(label, "tablet"),
    desktop: placeholderImage(label, "desktop"),
  };
}

function escapeXml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}
