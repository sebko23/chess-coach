import { MantineProvider, createTheme } from "@mantine/core";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Provider, createStore } from "jotai";
import { afterEach, describe, expect, test, vi } from "vitest";

vi.mock("@/bindings", () => ({
  commands: {
    sidecarAvailable: vi.fn(async () => true),
    readBackendDescriptor: vi.fn(async () => ({
      status: "ok",
      data: JSON.stringify({
        backend_version: "0.1.0",
        host: "127.0.0.1",
        port: 8765,
        protocol_version: "1.0.0",
        session_token: "test-token",
      }),
    })),
  },
}));
vi.mock("@tauri-apps/api/app", () => ({
  getVersion: vi.fn(async () => "0.1.0"),
}));

import LlmModelsTab from "./LlmModelsTab";
import SetupDiagnosticsCard from "@/components/SetupDiagnosticsCard";
import { backendDescriptorAtom } from "@/state/atoms/coach";

const theme = createTheme({});

// jsdom has no ResizeObserver; Mantine's inputs/selects need one to render.
if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
}
const CUSTOM_STATE = {
  active_profile_id: "custom",
  destination_label: "custom endpoint (example.com)",
  profiles: [
    {
      id: "openrouter",
      label: "OpenRouter",
      kind: "openai_compatible",
      base_url: "https://openrouter.ai/api/v1",
      display_endpoint: "https://openrouter.ai/api/v1",
      primary_model: "z-ai/glm-5.2",
      fallback_model: "z-ai/glm-4.5-air",
      timeout_s: 60,
      insecure_http: false,
      is_preset: true,
      key_optional: false,
      has_key: false,
      key_source: "none",
      legacy_env_in_use: false,
      destination_label: "OpenRouter (openrouter.ai)",
      suggested_models: ["z-ai/glm-5.2"],
    },
    {
      id: "custom",
      label: "Custom OpenAI-compatible",
      kind: "openai_compatible",
      base_url: "https://example.com/v1",
      display_endpoint: "https://example.com/v1",
      primary_model: "my-model",
      fallback_model: null,
      timeout_s: 60,
      insecure_http: false,
      is_preset: false,
      key_optional: false,
      has_key: false,
      key_source: "none",
      legacy_env_in_use: false,
      destination_label: "custom endpoint (example.com)",
      suggested_models: ["my-model"],
    },
  ],
};

function storeWithDescriptor() {
  const store = createStore();
  store.set(backendDescriptorAtom, {
    backend_version: "0.1.0",
    host: "127.0.0.1",
    port: 8765,
    protocol_version: "1.0.0",
    session_token: "test-token",
  });
  return store;
}

function renderWithStore(node: React.ReactNode) {
  return render(
    <Provider store={storeWithDescriptor()}>
      <MantineProvider theme={theme}>{node}</MantineProvider>
    </Provider>,
  );
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  localStorage.clear();
});

describe("LlmModelsTab (Beta-2 PR-3)", () => {
  test("egress text names the active provider destination, not OpenRouter", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify(CUSTOM_STATE), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    renderWithStore(<LlmModelsTab />);
    await waitFor(() => expect(screen.getByTestId("llm-egress")).toBeTruthy());
    const egress = screen.getByTestId("llm-egress").textContent ?? "";
    expect(egress).toContain("custom endpoint (example.com)");
    expect(egress).not.toContain("OpenRouter");
  });

  test("typing and saving an API key never touches localStorage", async () => {
    const secret = "test-key-never-persisted-0001";
    const setItem = vi.spyOn(Storage.prototype, "setItem");
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (
        url.endsWith("/v1/settings/llm") &&
        (!init || init.method === undefined || init.method === "GET")
      ) {
        return new Response(JSON.stringify(CUSTOM_STATE), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.includes("/profiles/custom/key") && init?.method === "PUT") {
        const custom = { ...CUSTOM_STATE.profiles[1], has_key: true, key_source: "keyring" };
        return new Response(JSON.stringify(custom), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify(CUSTOM_STATE), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    renderWithStore(<LlmModelsTab />);
    const input = await screen.findByPlaceholderText(/Enter API key|Saved in OS keyring/);
    fireEvent.change(input, { target: { value: secret } });
    fireEvent.click(screen.getByRole("button", { name: "Save key" }));
    await waitFor(() => {
      const put = fetchSpy.mock.calls.find(
        ([url, init]) =>
          String(url).includes("/profiles/custom/key") && (init as RequestInit)?.method === "PUT",
      );
      expect(put).toBeTruthy();
    });
    expect(setItem).not.toHaveBeenCalled();
    expect(JSON.stringify({ ...localStorage })).not.toContain(secret);
    expect(localStorage.length).toBe(0);
  });
});

describe("SetupDiagnosticsCard (Beta-2 PR-3)", () => {
  test("uses the backend destination label and has no static OpenRouter setup text", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/v1/system/health")) {
        return new Response(
          JSON.stringify({
            status: "ok",
            components: [
              { name: "gateway", status: "ok" },
              { name: "storage", status: "ok" },
              { name: "engine", status: "ok" },
              { name: "llm", status: "ok", message: null },
            ],
            uptime_seconds: 1,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(JSON.stringify(CUSTOM_STATE), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    renderWithStore(<SetupDiagnosticsCard />);
    await waitFor(() =>
      expect(
        screen.getByText(/AI narration is enabled for custom endpoint \(example.com\)/),
      ).toBeTruthy(),
    );
    expect(document.body.textContent ?? "").not.toContain("OpenRouter");
    expect(document.body.textContent ?? "").not.toContain("OPENROUTER_API_KEY");
  });
});
