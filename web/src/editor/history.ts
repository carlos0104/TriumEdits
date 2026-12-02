import { useCallback, useReducer } from "react";

const LIMIT = 200;

type State<D> = { past: D[]; present: D; future: D[]; lastKey: string | null; version: number };

type Action<D> =
  | { type: "commit"; doc: D; key?: string }
  | { type: "undo" }
  | { type: "redo" }
  | { type: "reset"; doc: D };

export function historyReducer<D>(state: State<D>, action: Action<D>): State<D> {
  switch (action.type) {
    case "commit": {
      if (action.doc === state.present) return state;
      // Consecutive edits with the same key (a slider drag) become one undo step.
      const coalesce = action.key != null && action.key === state.lastKey;
      const past = coalesce ? state.past : [...state.past, state.present].slice(-LIMIT);
      return { past, present: action.doc, future: [], lastKey: action.key ?? null, version: state.version + 1 };
    }
    case "undo": {
      if (!state.past.length) return state;
      const previous = state.past[state.past.length - 1];
      return { past: state.past.slice(0, -1), present: previous, future: [state.present, ...state.future], lastKey: null, version: state.version + 1 };
    }
    case "redo": {
      if (!state.future.length) return state;
      const [next, ...rest] = state.future;
      return { past: [...state.past, state.present], present: next, future: rest, lastKey: null, version: state.version + 1 };
    }
    case "reset":
      return { past: [], present: action.doc, future: [], lastKey: null, version: 0 };
  }
}

export function useHistory<D>(initial: D) {
  const [state, dispatch] = useReducer(historyReducer<D>, { past: [], present: initial, future: [], lastKey: null, version: 0 });
  return {
    doc: state.present,
    version: state.version,
    canUndo: state.past.length > 0,
    canRedo: state.future.length > 0,
    commit: useCallback((doc: D, key?: string) => dispatch({ type: "commit", doc, key }), []),
    undo: useCallback(() => dispatch({ type: "undo" }), []),
    redo: useCallback(() => dispatch({ type: "redo" }), []),
    reset: useCallback((doc: D) => dispatch({ type: "reset", doc }), []),
  };
}
