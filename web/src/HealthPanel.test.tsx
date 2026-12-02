import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { HealthPanel } from "./HealthPanel";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("HealthPanel", () => {
  it("shows each server component from /api/v2/health", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          ok: false,
          version: "0.1.0",
          components: {
            database: { ok: true, detail: "migração 0001" },
            redis: { ok: false, detail: "ConnectionError" },
          },
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    render(<HealthPanel />);

    expect(await screen.findByText("Servidor com problemas")).toBeTruthy();
    expect(screen.getByText("ok · migração 0001")).toBeTruthy();
    expect(screen.getByText("falha · ConnectionError")).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith("/api/v2/health", expect.anything());
  });

  it("reports an unreachable server", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("", { status: 502 })));
    render(<HealthPanel />);
    expect((await screen.findByRole("alert")).textContent).toContain("HTTP 502");
  });
});
