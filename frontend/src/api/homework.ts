import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "./client";
import { unwrap } from "./errors";
import type { components } from "./schema";

type Assignment = components["schemas"]["AssignmentIn"];
type Review = components["schemas"]["ReviewIn"];
export type Homework = components["schemas"]["HomeworkOut"];

type HomeworkAction =
  | { kind: "assign"; body: Assignment }
  | { kind: "submit"; id: string; text: string }
  | { kind: "review"; id: string; body: Review };

export function useHomework(student_id: string) {
  return useQuery({
    queryKey: ["homework", student_id],
    queryFn: () =>
      unwrap(
        api.GET("/api/students/{student_id}/homework", {
          params: { path: { student_id } },
        }),
      ),
  });
}

export function useHomeworkAction(student_id: string) {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: (action: HomeworkAction) => {
      if (action.kind === "assign") {
        return unwrap(
          api.POST("/api/students/{student_id}/homework", {
            params: { path: { student_id } },
            body: action.body,
          }),
        );
      }
      const params = { path: { student_id, homework_id: action.id } };
      return action.kind === "submit"
        ? unwrap(
            api.POST(
              "/api/students/{student_id}/homework/{homework_id}/submit",
              {
                params,
                body: { text: action.text },
              },
            ),
          )
        : unwrap(
            api.POST(
              "/api/students/{student_id}/homework/{homework_id}/review",
              {
                params,
                body: action.body,
              },
            ),
          );
    },
    onSuccess: () => cache.invalidateQueries({ queryKey: ["homework"] }),
  });
}

export function useReviewQueue(enabled: boolean) {
  return useQuery({
    queryKey: ["homework", "review-queue"],
    queryFn: () => unwrap(api.GET("/api/homework/review-queue")),
    enabled,
  });
}
