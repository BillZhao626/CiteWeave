// Position a user mark inside its own page viewport. Preserve the surrounding
// paragraph when possible, and start at the leading edge of an oversized mark.
export function reviewPosition(
  pane: HTMLElement,
  anchor: HTMLElement,
  kind: "selection" | "line" = "selection",
) {
  const frame = pane.getBoundingClientRect();
  const box = anchor.getBoundingClientRect();
  const h = pane.clientHeight,
    w = pane.clientWidth;
  // A search line can be a caption below a plot or a header above a table.
  // A selected area already has an explicit beginning and end.
  const spare = Math.max(0, (h - box.height) / 2);
  const margin = kind === "line" ? spare : Math.min(h / 3, spare);
  const x = box.left - frame.left - pane.clientLeft;
  const y = box.top - frame.top - pane.clientTop;
  return {
    top: Math.max(0, pane.scrollTop + y - margin),
    left:
      x >= 0 && x + box.width <= w
        ? pane.scrollLeft
        : Math.max(0, pane.scrollLeft + x - Math.max(0, (w - box.width) / 2)),
  };
}
