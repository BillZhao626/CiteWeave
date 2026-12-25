import type { components } from "./generated/api";

type Region = Pick<
  components["schemas"]["Box"],
  "left" | "top" | "right" | "bottom"
>;
type ReadPatch = (
  x: number,
  y: number,
  width: number,
  height: number,
) => ArrayLike<number>;

// A successful PDF.js render can still be blank when CMaps are absent.
// Compare pixels before drawing overlays. This catches blank regions only,
// it neither decodes characters nor certifies the meaning of a citation.
export function containsDetail(
  width: number,
  height: number,
  ranges: Region[],
  read: ReadPatch,
) {
  if (!ranges.length) return true; // An adjacent page has no promised highlight.
  if (width < 1 || height < 1) return false;
  for (const box of ranges) {
    const left = Math.max(0, Math.floor(box.left * width));
    const right = Math.min(width, Math.ceil(box.right * width));
    const top = Math.max(0, Math.floor(box.top * height));
    const bottom = Math.min(height, Math.ceil(box.bottom * height));
    if (!(left < right && top < bottom)) continue;
    let first: number | undefined;
    for (let y = top; y < bottom; y += 128) {
      for (let x = left; x < right; x += 512) {
        const data = read(
          x,
          y,
          Math.min(right - x, 512),
          Math.min(bottom - y, 128),
        );
        for (let k = 0; k < data.length; k += 4) {
          if (data[k + 3] === 0) continue;
          const rgb = (data[k] << 16) | (data[k + 1] << 8) | data[k + 2];
          if (first === undefined) first = rgb;
          else if (rgb !== first) return true;
        }
      }
    }
  }
  return false;
}
