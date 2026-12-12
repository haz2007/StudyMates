import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { makeMe, mockApi } from "@/test/api";
import { renderApp } from "@/test/render";

function calendar(overrides: Record<string, unknown> = {}) {
  return {
    user_id: "user-1",
    student_id: null,
    timezone: "Europe/Moscow",
    allowed_actions: [],
    sources: [],
    places: [],
    rules: [],
    subjects: [],
    ...overrides,
  };
}

function todos() {
  const card = screen
    .getByRole("heading", { name: "Требует внимания" })
    .closest("section")!;
  return within(card);
}

describe("home page", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  it("puts what needs doing first and leads into every section", async () => {
    mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/tutor/students": { body: [] },
      "GET /api/invitations": {
        body: [
          {
            id: "inv-1",
            kind: "student",
            status: "pending",
            email: "ivan@example.com",
            created_at: "2026-12-05T00:00:00Z",
            expires_at: "2026-12-12T00:00:00Z",
            accepted_at: null,
            student_terms: null,
            student_id: null,
            student_name: null,
            permissions: null,
          },
          {
            id: "inv-2",
            kind: "student",
            status: "expired",
            email: null,
            created_at: "2026-11-01T00:00:00Z",
            expires_at: "2026-11-08T00:00:00Z",
            accepted_at: null,
            student_terms: null,
            student_id: null,
            student_name: null,
            permissions: null,
          },
        ],
      },
      "GET /api/schedule": {
        body: calendar({
          sources: [{ id: "src-1", name: "ВШЭ", last_sync_error: "timeout" }],
        }),
      },
    });
    const { router, user } = renderApp("/app");

    await screen.findByRole("heading", { name: "Здравствуйте, Анна Петрова!" });
    // Every list has loaded once the last nudge shows up.
    await screen.findByText(/^1 приглашение ждёт ответа/);
    await screen.findByText("Пока никого");
    expect(
      todos().getByText("Не удалось обновить расписание «ВШЭ»."),
    ).toBeInTheDocument();
    expect(todos().getByRole("link", { name: "Проверить" })).toHaveAttribute(
      "href",
      "/app/schedule?tab=sources",
    );
    expect(todos().getByRole("link", { name: "Задать" })).toHaveAttribute(
      "href",
      "/app/schedule/rules?tab=rules",
    );
    expect(todos().getByText(/^1 приглашение ждёт ответа/)).toBeInTheDocument();
    // An invitation is out already: no nudge to invite the first student.
    expect(todos().queryByRole("link", { name: "Пригласить" })).toBeNull();

    await user.click(screen.getByText("Все разделы"));
    expect(screen.getByRole("link", { name: /^Ученики/ })).toHaveTextContent(
      "Пока никого",
    );
    expect(
      screen.getByRole("link", { name: /^Приглашения/ }),
    ).toHaveTextContent("1 ждёт ответа");
    expect(
      screen.getByRole("link", { name: /^Расписание пар/ }),
    ).toHaveTextContent("1 источник");

    await user.click(screen.getByRole("link", { name: /^Пригласить ученика/ }));
    await screen.findByRole("heading", { name: "Кабинет репетитора" });
    expect(router.state.location.pathname).toBe("/app/tutor");
    expect(router.state.location.search).toBe("?tab=invite");
  });

  it("asks a student about a parent waiting for consent", async () => {
    mockApi({
      "GET /api/me": {
        body: makeMe({
          roles: ["student"],
          tutor: null,
          student: { id: "student-1", birth_date: "2006-04-01" },
        }),
      },
      "GET /api/invitations": { body: [] },
      "GET /api/schedule": { body: calendar() },
      "GET /api/students/student-1": {
        body: {
          id: "student-1",
          full_name: "Анна Петрова",
          birth_date: "2006-04-01",
          has_account: true,
          guardian_consent_required: true,
          tutorings: [],
          guardians: [
            {
              link_id: "link-1",
              guardian_id: "parent-1",
              guardian_name: "Ольга Кузнецова",
              permissions: {
                schedule: true,
                homework: true,
                finance: true,
                feedback: true,
              },
              consent_status: "pending",
              allowed_actions: ["guardian_link.consent"],
            },
          ],
          allowed_actions: ["student.view", "student.edit"],
        },
      },
    });
    const { user } = renderApp("/app");

    expect(
      await screen.findByText("Ольга Кузнецова просит доступ к вашей учёбе."),
    ).toBeInTheDocument();
    expect(todos().getByRole("link", { name: "Решить" })).toHaveAttribute(
      "href",
      "/app/student?tab=parents",
    );
    expect(
      await todos().findByRole("link", { name: "Добавить" }),
    ).toHaveAttribute("href", "/app/schedule?tab=sources");
    await user.click(screen.getByText("Все разделы"));
    expect(screen.getByRole("link", { name: /^Родители/ })).toHaveTextContent(
      "1 родитель",
    );
    expect(screen.queryByRole("heading", { name: "Репетитор" })).toBeNull();
  });
});
