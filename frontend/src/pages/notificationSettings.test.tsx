import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { makeMe, mockApi } from "@/test/api";
import { renderApp } from "@/test/render";

afterEach(() => {
  vi.unstubAllGlobals();
});

it("lets a student opt in to email and explains unavailable Telegram", async () => {
  const { calls } = mockApi({
    "GET /api/me": {
      body: makeMe({
        roles: ["student"],
        tutor: null,
        student: { id: "student-1", birth_date: "2008-05-01" },
      }),
    },
    "GET /api/notifications/preferences": {
      body: {
        channel: "off",
        telegram_available: false,
        telegram_connected: false,
      },
    },
    "PUT /api/notifications/preferences": {
      body: {
        channel: "email",
        telegram_available: false,
        telegram_connected: false,
      },
    },
  });
  const { user } = renderApp("/app/profile?tab=notifications");
  const channels = within(
    await screen.findByRole("group", { name: "Канал уведомлений" }),
  );
  expect(channels.getByRole("button", { name: /Telegram/ })).toBeDisabled();
  const email = channels.getByRole("button", { name: /Почта/ });
  await user.click(email);
  await waitFor(() => expect(email).toHaveAttribute("aria-pressed", "true"));
  expect(
    calls.some(
      (call) =>
        call.method === "PUT" && call.path === "/api/notifications/preferences",
    ),
  ).toBe(true);
});
