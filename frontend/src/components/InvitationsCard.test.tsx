import { screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { makeMe, mockApi } from "@/test/api";
import { renderApp } from "@/test/render";

const EXPIRED = {
  id: "inv-1",
  kind: "student",
  status: "expired",
  email: "ivan@example.com",
  created_at: "2026-11-01T00:00:00Z",
  expires_at: "2026-11-08T00:00:00Z",
  accepted_at: null,
  student_terms: {
    subject: "Математика",
    price_kopecks: 150000,
    duration_minutes: 60,
    format: "online",
  },
  student_id: null,
  student_name: null,
  permissions: null,
};

describe("sent invitations", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("sends an expired invitation again with a new link", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/invitations": { body: [EXPIRED] },
      "POST /api/invitations/inv-1/resend": {
        body: {
          invitation: { ...EXPIRED, status: "pending" },
          url: "http://localhost:5173/invite/new-token",
        },
      },
    });
    const { user } = renderApp("/app/tutor?tab=invitations");

    await user.click(
      await screen.findByRole("button", { name: "Отправить ещё раз" }),
    );

    expect(
      await screen.findByText(/Старая ссылка больше не работает/),
    ).toHaveTextContent("Письмо с новой ссылкой отправлено ещё раз.");
    await waitFor(() =>
      expect(
        calls.some((call) => call.path === "/api/invitations/inv-1/resend"),
      ).toBe(true),
    );
  });
});
