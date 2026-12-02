import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import type { Doc } from "./document";

export type SaveState = "saved" | "dirty" | "saving" | "error" | "conflict";

type SaveOut = { revision: number; updated_at: string };

/**
 * Saves the document as a new revision shortly after edits stop.
 * Uses the revision number it last saw, so a save from another tab is detected (409)
 * instead of silently overwritten.
 */
export function useAutosave(projectId: string, doc: Doc, version: number, initialRevision: number, delayMs = 1500) {
  const [state, setState] = useState<SaveState>("saved");
  const [message, setMessage] = useState("");
  const revision = useRef(initialRevision);
  const savedVersion = useRef(version);
  const latest = useRef({ doc, version });
  latest.current = { doc, version };
  const inFlight = useRef<Promise<void> | null>(null);

  const save = useCallback(async (): Promise<boolean> => {
    if (inFlight.current) await inFlight.current;
    const { doc: current, version: currentVersion } = latest.current;
    if (currentVersion === savedVersion.current) return true;
    setState("saving");
    let ok = false;
    const run = (async () => {
      try {
        const out = await api<SaveOut>(`/projects/${projectId}/document`, {
          method: "PUT",
          json: { base_revision: revision.current, document: current },
        });
        revision.current = out.revision;
        savedVersion.current = currentVersion;
        setState(latest.current.version === currentVersion ? "saved" : "dirty");
        setMessage("");
        ok = true;
      } catch (error) {
        if (error instanceof ApiError && error.status === 409) {
          setState("conflict");
          setMessage("O projeto foi alterado em outra aba ou aparelho.");
        } else {
          setState("error");
          setMessage(error instanceof ApiError ? error.message : "Falha ao salvar.");
        }
      }
    })();
    inFlight.current = run;
    await run;
    inFlight.current = null;
    return ok;
  }, [projectId]);

  useEffect(() => {
    if (version === savedVersion.current) return;
    setState((s) => (s === "conflict" ? s : "dirty"));
    const timer = setTimeout(() => {
      if (latestState.current !== "conflict") void save();
    }, delayMs);
    return () => clearTimeout(timer);
  }, [version, save, delayMs]);

  const latestState = useRef(state);
  latestState.current = state;

  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      if (latest.current.version !== savedVersion.current) event.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, []);

  return { state, message, save, revision: revision.current };
}
