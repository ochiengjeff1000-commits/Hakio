import { useCallback, useEffect, useState } from "react";

/** Counts down in whole seconds; `start(n)` restarts it. */
export function useCooldown(initial = 0) {
  const [left, setLeft] = useState(initial);
  useEffect(() => {
    if (left <= 0) return;
    const t = setTimeout(() => setLeft((l) => l - 1), 1000);
    return () => clearTimeout(t);
  }, [left]);
  const start = useCallback((n: number) => setLeft(n), []);
  return { left, start };
}
