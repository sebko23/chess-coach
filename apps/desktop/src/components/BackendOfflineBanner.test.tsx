import { afterEach, describe, expect, test, vi } from "vitest";
import { createStore, Provider } from "jotai";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createTheme, MantineProvider } from "@mantine/core";

// jsdom has no Tauri bridge: mock the bindings module so the discovery call
// and the start flow are observable without the Rust side.
vi.mock("@/bindings", () => ({
  commands: {
    sidecarAvailable: vi.fn(),
    spawnBackend: vi.fn(),
    readBackendDescriptor: vi.fn(),
  },
}));

// Default to a live backend; stale-descriptor tests override this to false.
const probeBackendMock = vi.hoisted(() => vi.fn(async () => true));
vi.mock("@/utils/backendProbe", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/utils/backendProbe")>();
  return { ...actual, probeBackend: probeBackendMock };
});

// Imported after vi.mock so the mocked module is used.
import { commands } from "@/bindings";
import BackendOfflineBanner from "./BackendOfflineBanner";
import { backendDescriptorAtom } from "@/state/atoms/coach";

// Vite raw import of the root layout source: the shell-wiring guard below.
import rootSource from "../routes/__root.tsx?raw";

const theme = createTheme({});

// The JSON backend.json carries (see gateway/descriptor.py).
const descriptorJson = JSON.stringify({
  backend_version: "0.1.0",
  host: "127.0.0.1",
  port: 8765,
  protocol_version: "1.0.0",
  session_token: "test-token",
});

const mockedSidecarAvailable = vi.mocked(commands.sidecarAvailable);
const mockedSpawnBackend = vi.mocked(commands.spawnBackend);
const mockedReadBackendDescriptor = vi.mocked(commands.readBackendDescriptor);

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  probeBackendMock.mockResolvedValue(true);
});

function renderBanner(store = createStore()) {
  return render(
    <Provider store={store}>
      <MantineProvider theme={theme}>
        <BackendOfflineBanner />
      </MantineProvider>
    </Provider>,
  );
}

describe("BackendOfflineBanner (PR-B2 app-shell discovery)", () => {
  test("shows the offline banner and starts the bundled sidecar on click", async () => {
    mockedSidecarAvailable.mockResolvedValue(true);
    // First read is the onMount discovery; afterwards the sidecar has bound.
    mockedReadBackendDescriptor
      .mockResolvedValueOnce({ status: "ok", data: null })
      .mockResolvedValue({ status: "ok", data: descriptorJson });
    mockedSpawnBackend.mockResolvedValue({ status: "ok", data: 4242 });

    renderBanner();

    await waitFor(() => expect(screen.getByText("Backend offline")).toBeTruthy());
    const button = await screen.findByRole("button", { name: "Start the bundled backend" });
    fireEvent.click(button);

    await waitFor(() => expect(mockedSpawnBackend).toHaveBeenCalledTimes(1));
    // The descriptor lands and the banner clears itself.
    await waitFor(() => expect(screen.queryByText("Backend offline")).toBeNull(), {
      timeout: 4000,
    });
  });

  test("renders nothing while a live descriptor is loaded", async () => {
    mockedSidecarAvailable.mockResolvedValue(true);
    mockedReadBackendDescriptor.mockResolvedValue({ status: "ok", data: descriptorJson });

    const store = createStore();
    store.set(backendDescriptorAtom, JSON.parse(descriptorJson));
    renderBanner(store);

    expect(screen.queryByText("Backend offline")).toBeNull();
    await waitFor(() => expect(mockedReadBackendDescriptor).toHaveBeenCalled());
    await waitFor(() => expect(probeBackendMock).toHaveBeenCalled());
    expect(screen.queryByText("Backend offline")).toBeNull();
  });

  test("treats a descriptor whose backend does not answer as offline", async () => {
    probeBackendMock.mockResolvedValue(false);
    mockedSidecarAvailable.mockResolvedValue(true);
    mockedReadBackendDescriptor.mockResolvedValue({ status: "ok", data: descriptorJson });

    renderBanner();

    await waitFor(() => expect(screen.getByText("Backend offline")).toBeTruthy());
    expect(await screen.findByRole("button", { name: "Start the bundled backend" })).toBeTruthy();
    expect(probeBackendMock).toHaveBeenCalled();
  });

  test("offers no start button when no bundled sidecar is present", async () => {
    mockedSidecarAvailable.mockResolvedValue(false);
    mockedReadBackendDescriptor.mockResolvedValue({ status: "ok", data: null });

    renderBanner();

    await waitFor(() => expect(screen.getByText("Backend offline")).toBeTruthy());
    expect(await screen.findByText(/Start chess-coach-gateway/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Start the bundled backend" })).toBeNull();
  });

  test("the root layout (app shell) mounts the banner on every route", () => {
    expect(rootSource).toContain('from "@/components/BackendOfflineBanner"');
    expect(rootSource).toContain("<BackendOfflineBanner />");
  });
});
