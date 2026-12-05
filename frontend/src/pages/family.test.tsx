import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { StudentDetail } from "@/api/types";
import { GUEST, makeMe, mockApi } from "@/test/api";
import { renderApp } from "@/test/render";

const INVITATION = {
  id: "inv-1",
  kind: "student",
  status: "pending",
  email: null,
  created_at: "2026-12-03T10:00:00Z",
  expires_at: "2026-12-10T10:00:00Z",
  accepted_at: null,
  student_terms: {
    subject: "Физика",
    price_kopecks: 120_050,
    duration_minutes: 90,
    format: "offline",
  },
  student_id: null,
  student_name: "Иван",
  permissions: null,
} as const;

function student(overrides: Partial<StudentDetail> = {}): StudentDetail {
  return {
    id: "student-1",
    full_name: "Иван Ученик",
    birth_date: "2000-01-15",
    has_account: true,
    guardian_consent_required: true,
    tutorings: [],
    guardians: [],
    allowed_actions: [
      "student.view",
      "student.edit",
      "student.invite_guardian",
      "student.manage_guardians",
    ],
    ...overrides,
  };
}

describe("family and invitations", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("a tutor invites a student: the price is sent in kopecks", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe() },
      "GET /api/tutor/students": { body: [] },
      "GET /api/invitations": { body: [] },
      "POST /api/invitations": {
        status: 201,
        body: {
          invitation: INVITATION,
          url: "http://localhost:5173/invite/abc",
        },
      },
    });
    const { user } = renderApp("/app/tutor?tab=invite");

    const card = (
      await screen.findByRole("heading", { name: "Пригласить ученика" })
    ).closest("section") as HTMLElement;
    const form = within(card);
    await user.clear(form.getByLabelText("Предмет"));
    await user.type(form.getByLabelText("Предмет"), "Физика");
    await user.type(form.getByLabelText("Цена занятия, ₽"), "1 200,50");
    await user.selectOptions(form.getByLabelText("Длительность"), "90");
    await user.selectOptions(form.getByLabelText("Формат"), "offline");
    await user.type(form.getByLabelText("Имя ученика"), "Иван");
    await user.click(form.getByRole("button", { name: "Создать приглашение" }));

    expect(
      await form.findByDisplayValue("http://localhost:5173/invite/abc"),
    ).toBeInTheDocument();
    const created = calls.find(
      (call) => call.method === "POST" && call.path === "/api/invitations",
    );
    expect(created?.body).toEqual({
      kind: "student",
      subject: "Физика",
      price_kopecks: 120_050,
      duration_minutes: 90,
      format: "offline",
      student_name: "Иван",
      email: null,
    });
  });

  it("a guest sees the offer and is asked to sign up as a student", async () => {
    mockApi({
      ...GUEST,
      "POST /api/invitations/lookup": {
        body: {
          kind: "student",
          status: "pending",
          inviter_name: "Анна Петрова",
          expires_at: INVITATION.expires_at,
          student_terms: INVITATION.student_terms,
          student_name: "Иван",
          permissions: null,
        },
      },
    });
    renderApp("/invite/abc");

    await screen.findByRole("heading", {
      name: "Анна Петрова приглашает на занятия",
    });
    expect(screen.getByText("Физика")).toBeInTheDocument();
    expect(screen.getByText("90 минут")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Создать аккаунт" }),
    ).toHaveAttribute("href", "/register?next=%2Finvite%2Fabc&role=student");
  });

  it("a parent accepts a tutor's invitation for a child", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe({ roles: ["parent"], tutor: null }) },
      "POST /api/invitations/lookup": {
        body: {
          kind: "student",
          status: "pending",
          inviter_name: "Анна Петрова",
          expires_at: INVITATION.expires_at,
          student_terms: INVITATION.student_terms,
          student_name: null,
          permissions: null,
        },
      },
      "GET /api/children": {
        body: [
          {
            link_id: "link-1",
            student_id: "child-1",
            full_name: "Маша",
            consent_status: "not_required",
            permissions: {
              schedule: true,
              homework: true,
              finance: true,
              feedback: true,
            },
            student: student({
              id: "child-1",
              full_name: "Маша",
              has_account: false,
              guardian_consent_required: false,
            }),
          },
        ],
      },
      "POST /api/invitations/accept": {
        body: { kind: "student", student_id: "child-1", tutoring_id: "t-1" },
      },
      "GET /api/students/child-1": {
        body: student({ id: "child-1", full_name: "Маша", has_account: false }),
      },
    });
    const { router, user } = renderApp("/invite/abc");

    await user.click(await screen.findByLabelText("Маша"));
    await user.click(
      screen.getByRole("button", { name: "Принять приглашение" }),
    );

    await screen.findByRole("heading", { name: "Маша" });
    expect(router.state.location.pathname).toBe("/app/students/child-1");
    const accepted = calls.find(
      (call) => call.path === "/api/invitations/accept",
    );
    expect(accepted?.body).toEqual({ token: "abc", student_id: "child-1" });
  });

  it("an adult student consents to a parent's access", async () => {
    let consented = false;
    const guardian = {
      link_id: "link-1",
      guardian_id: "parent-1",
      guardian_name: "Ольга",
      permissions: {
        schedule: true,
        homework: true,
        finance: false,
        feedback: false,
      },
      allowed_actions: [
        "guardian_link.consent",
        "guardian_link.edit",
        "guardian_link.revoke",
      ] as StudentDetail["allowed_actions"],
    };
    const { calls } = mockApi({
      "GET /api/me": {
        body: makeMe({
          id: "user-2",
          roles: ["student"],
          tutor: null,
          student: { id: "student-1", birth_date: "2000-01-15" },
        }),
      },
      "GET /api/students/student-1": () => ({
        body: student({
          guardians: [
            { ...guardian, consent_status: consented ? "granted" : "pending" },
          ],
        }),
      }),
      "GET /api/invitations": { body: [] },
      "POST /api/guardian-links/link-1/consent": () => {
        consented = true;
        return { status: 204 };
      },
    });
    const { user } = renderApp("/app/student?tab=parents");

    expect(await screen.findByText("ждёт согласия")).toBeInTheDocument();
    expect(
      screen.getByText("расписание, домашние задания"),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Разрешить доступ" }));

    await screen.findByRole("button", { name: "Отозвать" });
    expect(screen.queryByText("ждёт согласия")).not.toBeInTheDocument();
    expect(
      calls.some((call) => call.path === "/api/guardian-links/link-1/consent"),
    ).toBe(true);
  });

  it("a student invites a parent without picking rights", async () => {
    const { calls } = mockApi({
      "GET /api/me": {
        body: makeMe({
          id: "user-2",
          roles: ["student"],
          tutor: null,
          student: { id: "student-1", birth_date: "2000-01-15" },
        }),
      },
      "GET /api/students/student-1": { body: student() },
      "GET /api/invitations": { body: [] },
      "POST /api/invitations": {
        status: 201,
        body: {
          id: "invitation-1",
          kind: "guardian",
          url: "http://localhost:5173/invite/xyz",
          expires_at: "2026-12-12T00:00:00Z",
        },
      },
    });
    const { user } = renderApp("/app/student?tab=parents");

    await screen.findByRole("heading", { name: "Пригласить родителя" });
    // The parent gets the full view; the student narrows it later with «Права».
    expect(screen.queryByText("Что видит родитель")).not.toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: "Создать приглашение" }),
    );

    await screen.findByText("Ссылка для родителя");
    expect(calls.find((call) => call.method === "POST")?.body).toMatchObject({
      kind: "guardian",
      student_id: "student-1",
      permissions: {
        schedule: true,
        homework: true,
        finance: true,
        feedback: true,
      },
    });
  });

  it("a parent adds a child without an account", async () => {
    const { calls } = mockApi({
      "GET /api/me": { body: makeMe({ roles: ["parent"], tutor: null }) },
      "GET /api/children": { body: [] },
      "POST /api/children": {
        status: 201,
        body: student({ id: "child-2", full_name: "Маша", has_account: false }),
      },
      "GET /api/students/child-2": {
        body: student({ id: "child-2", full_name: "Маша", has_account: false }),
      },
    });
    const { router, user } = renderApp("/app/parent?tab=add");

    await user.type(await screen.findByLabelText("Имя ребёнка"), "Маша");
    await user.click(screen.getByRole("button", { name: "Добавить" }));

    await screen.findByRole("heading", { name: "Маша" });
    expect(router.state.location.pathname).toBe("/app/students/child-2");
    expect(
      calls.find(
        (call) => call.path === "/api/children" && call.method === "POST",
      )?.body,
    ).toEqual({
      full_name: "Маша",
      birth_date: null,
    });
  });

  it("the only parent of a child without an account cannot leave", async () => {
    mockApi({
      "GET /api/me": { body: makeMe({ roles: ["parent"], tutor: null }) },
      "GET /api/students/child-1": {
        body: student({
          id: "child-1",
          full_name: "Маша",
          has_account: false,
          guardian_consent_required: false,
          guardians: [
            {
              link_id: "link-1",
              guardian_id: "user-1",
              guardian_name: "Анна Петрова",
              permissions: {
                schedule: true,
                homework: true,
                finance: true,
                feedback: true,
              },
              consent_status: "not_required",
              // The API leaves out revoke for the last parent in charge.
              allowed_actions: [],
            },
          ],
        }),
      },
    });
    renderApp("/app/students/child-1?tab=parents");

    expect(
      await screen.findByText(/Вы единственный родитель с полным доступом/),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Отказаться" }),
    ).not.toBeInTheDocument();
  });

  it("a user without the role is offered to add it", async () => {
    mockApi({
      "GET /api/me": { body: makeMe() },
    });
    renderApp("/app/parent");

    expect(
      await screen.findByRole("heading", {
        name: "Роль «Родитель» ещё не добавлена",
      }),
    ).toBeInTheDocument();
  });
});
