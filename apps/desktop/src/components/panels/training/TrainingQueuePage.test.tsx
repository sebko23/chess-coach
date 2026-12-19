import { afterEach, describe, expect, test, vi } from "vitest";
import { Provider, createStore } from "jotai";
import { createElement, type ComponentType } from "react";
import { render, cleanup, screen, fireEvent, waitFor } from "@testing-library/react";
import { MantineProvider, createTheme } from "@mantine/core";
import TrainingQueuePage from "./TrainingQueuePage";

// FU-66: `TrainingQueuePage` ordered the count from the seed response under
// `data.cards_created`, a key the route never returns. `POST
// /v1/training/seed-from-blunders` answers `{"created": <int>}`
// (services/chess_coach/gateway/routes/training.py), and the alert template
// also escaped its interpolations (`\${...}`), so the message printed the
// literal text `${data.cards_created}` rather than a number. This test renders
// the page against a mocked fetch, presses "Generate training cards from
// blunders", and asserts the confirmation alert shows the count the response
// carried — not `undefined`, not the raw template text.

const theme = createTheme({});

// The descriptor atom's onMount calls a Tauri command that does not exist in
// jsdom; disable it the same way ProfileDashboard.test.tsx does.
vi.mock("@/state/atoms/coach", async () => {
  const actual = await vi.importActual<typeof import("@/state/atoms/coach")>("@/state/atoms/coach");
  actual.backendDescriptorAtom.onMount = () => {};
  return actual;
});

import { backendDescriptorAtom } from "@/state/atoms/coach";

function makeStore() {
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

function jsonResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

const EMPTY_QUEUE = { due_count: 0, cards: [] };
const EMPTY_SCHEDULE = { schedule: [] };
const SEED_RESPONSE = { created: 3 };

/** Route the three fetches the page makes to their stubbed responses. */
function mockBackend() {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = String(input);
    if (url.includes("/v1/training/seed-from-blunders")) {
      return jsonResponse(SEED_RESPONSE);
    }
    if (url.includes("/v1/training/queue/default")) {
      return jsonResponse(EMPTY_QUEUE);
    }
    if (url.includes("/v1/training/schedule/default")) {
      return jsonResponse(EMPTY_SCHEDULE);
    }
    return new Response("{}", { status: 404 });
  });
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("TrainingQueuePage seed-from-blunders count (FU-66)", () => {
  test("the confirmation alert shows the created count the response returned", async () => {
    const alertSpy = vi.fn();
    vi.stubGlobal("alert", alertSpy);
    mockBackend();

    render(
      createElement(
        Provider,
        { store: makeStore() },
        createElement(
          MantineProvider,
          { theme },
          createElement(TrainingQueuePage as ComponentType),
        ),
      ),
    );

    const seedButton = await screen.findByText("Generate training cards from blunders");
    fireEvent.click(seedButton);

    await waitFor(() => {
      expect(alertSpy).toHaveBeenCalled();
    });
    const message = String(alertSpy.mock.calls[0][0]);
    expect(message).toBe("Created 3 training cards from blunders!");
    expect(message).not.toContain("undefined");
    expect(message).not.toContain("${");
  });
});
