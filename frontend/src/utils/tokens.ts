// Design tokens for JS consumers (charts). NOTE: lightweight-charts' color
// parser only understands hex/rgb/rgba/hsl — NOT oklch or color-mix. So these
// are hex approximations of the globals.css @theme oklch tokens; keep them
// visually in sync with that file (the DOM uses oklch, the canvas uses these).
export const chartTokens = {
  background: "transparent",
  text: "#9aa1ad", // muted
  grid: "#363b44", // border
  border: "#363b44",
  up: "#2ec27e", // pos (green)
  down: "#ef5b6b", // neg (red)
  accent: "#2bb8c9", // accent (cyan)
} as const;

export function cn(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(" ");
}
