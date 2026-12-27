import { useSyncExternalStore } from "react";

// Match the list-only breakpoint in find.css. A hidden preview has no
// viewport in which to place the first highlight. Do not fetch it early.
const narrow = "(max-width: 800px)";
function watchWidth(onChange: () => void) {
  const media = window.matchMedia(narrow);
  media.addEventListener("change", onChange);
  return () => media.removeEventListener("change", onChange);
}
const listOnly = () => window.matchMedia(narrow).matches;

export function useListOnly() {
  return useSyncExternalStore(watchWidth, listOnly);
}
