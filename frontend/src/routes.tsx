import { Navigate, type RouteObject } from "react-router";

import { AppLayout } from "@/components/AppLayout";
import { RoleGate } from "@/features/RoleGate";
import { GuestOnly, RequireAuth } from "@/features/session";
import { ForgotPasswordPage } from "@/pages/auth/ForgotPasswordPage";
import { LoginPage } from "@/pages/auth/LoginPage";
import { LogoutPage } from "@/pages/auth/LogoutPage";
import { RegisterPage } from "@/pages/auth/RegisterPage";
import { ResetPasswordPage } from "@/pages/auth/ResetPasswordPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { HomePage } from "@/pages/HomePage";
import { InvitePage } from "@/pages/InvitePage";
import { LessonsPage } from "@/pages/lessons/LessonsPage";
import { BookLessonPage } from "@/pages/lessons/BookLessonPage";
import { NotFoundPage } from "@/pages/NotFoundPage";
import { ParentPage } from "@/pages/parent/ParentPage";
import { ProfilePage } from "@/pages/ProfilePage";
import { SchedulePage } from "@/pages/schedule/SchedulePage";
import { TemplateEditorPage } from "@/pages/schedule/TemplateEditorPage";
import { StudentDetailPage } from "@/pages/students/StudentDetailPage";
import { StudentPage } from "@/pages/students/StudentPage";
import { TutorPage } from "@/pages/tutor/TutorPage";

export const routes: RouteObject[] = [
  { path: "/", element: <HomePage /> },
  {
    element: <GuestOnly />,
    children: [
      { path: "/login", element: <LoginPage /> },
      { path: "/register", element: <RegisterPage /> },
    ],
  },
  { path: "/logout", element: <LogoutPage /> },
  { path: "/forgot-password", element: <ForgotPasswordPage /> },
  { path: "/reset-password", element: <ResetPasswordPage /> },
  { path: "/invite/:token", element: <InvitePage /> },
  {
    path: "/app",
    element: <RequireAuth />,
    children: [
      {
        element: <AppLayout />,
        children: [
          { index: true, element: <DashboardPage /> },
          {
            path: "tutor",
            element: (
              <RoleGate role="tutor">
                <TutorPage />
              </RoleGate>
            ),
          },
          {
            path: "student",
            element: (
              <RoleGate role="student">
                <StudentPage />
              </RoleGate>
            ),
          },
          {
            path: "parent",
            element: (
              <RoleGate role="parent">
                <ParentPage />
              </RoleGate>
            ),
          },
          { path: "students/:studentId", element: <StudentDetailPage /> },
          { path: "students/:studentId/schedule", element: <SchedulePage /> },
          { path: "schedule", element: <SchedulePage /> },
          {
            // The rules editor and its calendar load only when opened.
            path: "schedule/rules",
            lazy: () =>
              import("@/pages/schedule/RulesPage").then((module) => ({
                Component: module.RulesPage,
              })),
          },
          {
            path: "schedule/template/:sourceId",
            element: <TemplateEditorPage />,
          },
          { path: "lessons", element: <LessonsPage /> },
          { path: "lessons/book/:tutoringId", element: <BookLessonPage /> },
          {
            path: "payments",
            element: <Navigate to="/app/lessons?section=payments" replace />,
          },
          { path: "profile", element: <ProfilePage /> },
        ],
      },
    ],
  },
  { path: "*", element: <NotFoundPage /> },
];
