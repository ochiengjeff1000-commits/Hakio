import { useEffect, useRef } from "react";

/** Calls `cb` every `ms` while the tab is visible, and once more when the tab becomes visible again. Pass null to pause. */
export function useInterval(cb: () => void, ms: number | null) {
  const saved = useRef(cb);
  saved.current = cb;
  useEffect(() => {
    if (ms == null) return;
    const run = () => { if (document.visibilityState === "visible") saved.current(); };
    const id = window.setInterval(run, ms);
    document.addEventListener("visibilitychange", run);
    return () => { window.clearInterval(id); document.removeEventListener("visibilitychange", run); };
  }, [ms]);
}
