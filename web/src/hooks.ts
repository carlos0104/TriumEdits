import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "./api";

type State<T> = { data: T | null; error: string; loading: boolean };

/** Load data; `reload` refetches. Optional polling while `pollWhile(data)` is true. */
export function useApi<T>(load: (signal: AbortSignal) => Promise<T>, deps: unknown[], pollWhile?: (data: T) => boolean) {
  const [state, setState] = useState<State<T>>({ data: null, error: "", loading: true });
  const [tick, setTick] = useState(0);
  const loadRef = useRef(load);
  loadRef.current = load;
  const pollRef = useRef(pollWhile);
  pollRef.current = pollWhile;

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    setState((s) => ({ ...s, loading: true }));
    loadRef
      .current(controller.signal)
      .then((data) => {
        setState({ data, error: "", loading: false });
        if (pollRef.current?.(data)) timer = setTimeout(() => setTick((t) => t + 1), 2000);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState((s) => ({ ...s, error: error instanceof ApiError ? error.message : String(error), loading: false }));
      });
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [...deps, tick]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { ...state, reload };
}
