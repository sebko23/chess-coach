import { createFileRoute, Outlet } from "@tanstack/react-router";

// Layout for the Games section so /games (index) and /games/$gameId render as
// sibling pages instead of the detail route being nested under the list page.
export const Route = createFileRoute("/games")({
  component: Outlet,
});
