import { afterEach, describe, expect, test, vi } from "vitest";
import { createStore, Provider } from "jotai";
import { cleanup, render } from "@testing-library/react";
import { MantineProvider, createTheme } from "@mantine/core";

// AppShellSection reads the AppShell context; the Sidebar is rendered bare here.
vi.mock("@mantine/core", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@mantine/core")>();
  return {
    ...actual,
    AppShellSection: ({ children }: { children?: React.ReactNode }) => <div>{children}</div>,
  };
});

vi.mock("@tanstack/react-router", () => ({
  useMatchRoute: () => () => false,
  Link: ({
    to,
    children,
    className,
  }: {
    to: string;
    children?: React.ReactNode;
    className?: string;
  }) => (
    <a href={to} className={className}>
      {children}
    </a>
  ),
}));

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

import { SideBar } from "./Sidebar";
import { showExperimentalFeaturesAtom } from "@/state/atoms";

const theme = createTheme({});

afterEach(() => {
  cleanup();
  localStorage.clear();
});

function hrefs(): string[] {
  return Array.from(document.querySelectorAll("a")).map((a) => a.getAttribute("href") ?? "");
}

function renderSidebar(store = createStore()) {
  return render(
    <Provider store={store}>
      <MantineProvider theme={theme}>
        <SideBar />
      </MantineProvider>
    </Provider>,
  );
}

describe("Sidebar experimental-destinations toggle (PR-B3)", () => {
  test("default OFF: only the core loop Board · Games · Coach · Practice · Settings show", () => {
    renderSidebar();
    expect(hrefs()).toEqual(["/", "/games", "/coach", "/practice", "/settings"]);
  });

  test("with 'Show experimental features' ON the eight experimental destinations appear", () => {
    const store = createStore();
    store.set(showExperimentalFeaturesAtom, true);
    renderSidebar(store);

    const all = hrefs();
    expect(all.slice(0, 4)).toEqual(["/", "/games", "/coach", "/practice"]);
    for (const url of [
      "/profile",
      "/repertoire",
      "/training",
      "/pdf",
      "/lichess",
      "/files",
      "/databases",
      "/engines",
    ]) {
      expect(all).toContain(url);
    }
    expect(all[all.length - 1]).toBe("/settings");
  });
});
