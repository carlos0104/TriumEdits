import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { asset, mockApi, USER } from "./test-utils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.pushState({}, "", "/");
});

const EMPTY_DASHBOARD = {
  totals: { projects: 0, media: 0, storage_bytes: 0 },
  recent_projects: [],
  recent_media: [],
  active_jobs: [],
};

describe("login", () => {
  it("shows the login form when there is no session, then the dashboard", async () => {
    let loggedIn = false;
    const calls = mockApi({
      "GET /api/v2/auth/me": () => (loggedIn ? USER : [401, { detail: "Faça login para continuar." }]),
      "POST /api/v2/auth/login": (init) => {
        const body = JSON.parse(String(init?.body));
        if (body.password !== "senha-correta") return [401, { detail: "E-mail ou senha incorretos." }];
        loggedIn = true;
        return USER;
      },
      "GET /api/v2/dashboard": () => EMPTY_DASHBOARD,
    });
    render(<App />);

    fireEvent.change(await screen.findByLabelText("E-mail"), { target: { value: "carlos@triumedits.dev" } });
    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "errada" } });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect((await screen.findByRole("alert")).textContent).toBe("E-mail ou senha incorretos.");

    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "senha-correta" } });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(await screen.findByText("Olá, Carlos")).toBeTruthy();
    expect(await screen.findByText("Você ainda não tem projetos.")).toBeTruthy();

    const login = calls.find((c) => c.path === "/api/v2/auth/login")!;
    expect((login.init?.headers as Record<string, string>)["x-trium-csrf"]).toBe("1");
  });

  it("returns to login when the session expires", async () => {
    mockApi({
      "GET /api/v2/auth/me": () => USER,
      "GET /api/v2/dashboard": () => [401, { detail: "Faça login para continuar." }],
    });
    render(<App />);
    expect(await screen.findByRole("button", { name: "Entrar" })).toBeTruthy();
  });
});

describe("dashboard", () => {
  it("shows real totals and recent items from the API", async () => {
    mockApi({
      "GET /api/v2/auth/me": () => USER,
      "GET /api/v2/dashboard": () => ({
        totals: { projects: 1, media: 2, storage_bytes: 5 * 1024 * 1024 },
        recent_projects: [
          { id: "p1", title: "Reels da loja", kind: "video", aspect_ratio: "9:16", duration_seconds: 0, revision: 1, created_at: new Date().toISOString(), updated_at: new Date().toISOString() },
        ],
        recent_media: [asset()],
        active_jobs: [],
      }),
    });
    render(<App />);
    expect(await screen.findByText("Reels da loja")).toBeTruthy();
    expect(screen.getByText("5 MB")).toBeTruthy();
    expect(screen.getByText("praia")).toBeTruthy();
  });
});

describe("library", () => {
  it("lists files, filters by kind and shows a 409 when a project uses the file", async () => {
    window.history.pushState({}, "", "/biblioteca");
    const calls = mockApi({
      "GET /api/v2/auth/me": () => USER,
      "GET /api/v2/media": (_init, url) =>
        url.searchParams.get("kind") === "audio"
          ? { items: [], total: 0 }
          : { items: [asset(), asset({ id: "a2", title: "logo", kind: "image", duration_seconds: null })], total: 2 },
      "GET /api/v2/media-folders": () => [],
      "GET /api/v2/media-tags": () => [],
      "GET /api/v2/media/a1": () => asset(),
      "DELETE /api/v2/media/a1": () => [409, { detail: { message: "Este arquivo está em uso e não pode ser removido.", projects: ["Promo"] } }],
    });
    render(<App />);
    expect(await screen.findByText("2 arquivos")).toBeTruthy();
    expect(screen.getByText("0:12")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Áudios" }));
    expect(await screen.findByText("Nenhum arquivo com esses filtros.")).toBeTruthy();
    expect(calls.some((c) => c.path === "/api/v2/media" && c.method === "GET")).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: "Todos" }));
    fireEvent.click(await screen.findByText("praia"));
    fireEvent.click(await screen.findByRole("button", { name: /Remover/ }));
    const confirm = await screen.findByRole("alertdialog");
    fireEvent.click(confirm.querySelector("button.button--danger")!);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("em uso");
    expect(alert.textContent).toContain("Promo");
  });
});
