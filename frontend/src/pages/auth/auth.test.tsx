import { screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { GUEST, apiError, makeMe, mockApi } from "@/test/api";
import { renderApp } from "@/test/render";

const EMPTY_CALENDAR = {
  user_id: "user-1",
  student_id: null,
  timezone: "Europe/Moscow",
  allowed_actions: [],
  sources: [],
  places: [],
  rules: [],
  subjects: [],
};

const TUTOR_HOME = {
  "GET /api/tutor/students": { body: [] },
  "GET /api/invitations": { body: [] },
  "GET /api/schedule": { body: EMPTY_CALENDAR },
};

describe("authentication", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  it("sends a guest from the app to the login page and back", async () => {
    mockApi({
      ...GUEST,
      ...TUTOR_HOME,
      "POST /api/auth/login": (body) =>
        (body as { password: string }).password === "correct horse"
          ? { body: makeMe() }
          : { status: 401, body: apiError("invalid_credentials") },
    });
    const { router, user } = renderApp("/app/tutor");

    await screen.findByRole("heading", { name: "Вход" });
    expect(router.state.location.search).toBe("?next=%2Fapp%2Ftutor");

    await user.type(screen.getByLabelText("Email"), "anna@example.com");
    await user.type(screen.getByLabelText("Пароль"), "wrong");
    await user.click(screen.getByRole("button", { name: "Войти" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Неверный email или пароль.",
    );

    await user.clear(screen.getByLabelText("Пароль"));
    await user.type(screen.getByLabelText("Пароль"), "correct horse");
    await user.click(screen.getByRole("button", { name: "Войти" }));

    await screen.findByRole("heading", { name: "Кабинет репетитора" });
    expect(router.state.location.pathname).toBe("/app/tutor");
  });

  it("registers a student with a birth date and the browser time zone", async () => {
    const { calls } = mockApi({
      ...GUEST,
      "POST /api/auth/register": {
        status: 201,
        body: makeMe({
          roles: ["student"],
          tutor: null,
          student: { id: "student-1", birth_date: "2008-04-01" },
        }),
      },
      "GET /api/students/student-1": {
        body: {
          id: "student-1",
          full_name: "Иван",
          birth_date: "2008-04-01",
          has_account: true,
          guardian_consent_required: false,
          tutorings: [],
          guardians: [],
          allowed_actions: ["student.view", "student.edit"],
        },
      },
      "GET /api/invitations": { body: [] },
      "GET /api/schedule": { body: EMPTY_CALENDAR },
    });
    const { user } = renderApp("/register?role=student");

    await user.type(await screen.findByLabelText("Имя и фамилия"), "Иван");
    await user.type(screen.getByLabelText("Email"), "ivan@example.com");
    await user.type(screen.getByLabelText("Пароль"), "short");
    await user.click(screen.getByRole("button", { name: "Создать аккаунт" }));
    expect(await screen.findByText("Минимум 8 символов.")).toBeInTheDocument();
    expect(calls.some((call) => call.path === "/api/auth/register")).toBe(
      false,
    );

    await user.type(screen.getByLabelText("Пароль"), " enough");
    await user.type(screen.getByLabelText("Дата рождения"), "2008-04-01");
    await user.click(screen.getByRole("button", { name: "Создать аккаунт" }));

    await screen.findByRole("heading", {
      name: "Здравствуйте, Анна Петрова!",
    });
    const register = calls.find((call) => call.path === "/api/auth/register");
    expect(register?.body).toMatchObject({
      role: "student",
      full_name: "Иван",
      birth_date: "2008-04-01",
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    });
  });

  it("opens the home page with the role used last time first", async () => {
    localStorage.setItem("studymates.activeRole", "parent");
    mockApi({
      ...TUTOR_HOME,
      "GET /api/me": { body: makeMe({ roles: ["tutor", "parent"] }) },
      "GET /api/children": { body: [] },
    });
    const { router, user } = renderApp("/app");

    await screen.findByRole("heading", { name: "Здравствуйте, Анна Петрова!" });
    await screen.findByRole("heading", { name: "Требует внимания" });
    await user.click(screen.getByText("Все разделы"));
    expect(
      screen
        .getAllByRole("heading", { level: 2 })
        .map((heading) => heading.textContent),
    ).toEqual([
      "Общая неделя",
      "Требует внимания",
      "Родитель",
      "Репетитор",
      "Расписание и профиль",
    ]);

    await user.click(screen.getByRole("link", { name: "Репетитор" }));

    await screen.findByRole("heading", { name: "Кабинет репетитора" });
    expect(router.state.location.pathname).toBe("/app/tutor");
    expect(localStorage.getItem("studymates.activeRole")).toBe("tutor");
  });

  it("logs out", async () => {
    let loggedIn = true;
    mockApi({
      ...TUTOR_HOME,
      "GET /api/me": () =>
        loggedIn
          ? { body: makeMe() }
          : { status: 401, body: apiError("not_authenticated") },
      "POST /api/auth/refresh": {
        status: 401,
        body: apiError("invalid_refresh_token"),
      },
      "GET /api/students/student-1": {
        body: {
          id: "student-1",
          full_name: "Иван",
          birth_date: null,
          has_account: true,
          guardian_consent_required: true,
          tutorings: [],
          guardians: [],
          allowed_actions: ["student.view"],
        },
      },
      "POST /api/auth/logout": () => {
        loggedIn = false;
        return { status: 204 };
      },
    });
    const { router, user } = renderApp("/app/students/student-1");

    await user.click(await screen.findByRole("link", { name: "Выйти" }));

    await screen.findByRole("heading", { name: "Вход" });
    // An intentional logout must not send the next person to the previous user's page.
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/login");
      expect(router.state.location.search).toBe("");
    });
  });
});
