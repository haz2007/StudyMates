import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import { api } from "./client";
import { unwrap } from "./errors";
import type { BusyRange } from "./schedule";
import type { LessonOut, SeriesOut } from "./types";

export const lessonsKey = ["lessons"] as const;

/** A lesson closes time for both sides: free time and slots change with it. */
function invalidateLessons(queryClient: QueryClient) {
  for (const key of [lessonsKey, ["schedule"]]) {
    void queryClient.invalidateQueries({ queryKey: key });
  }
}

/** Your lessons as a tutor and as a student, or one student's. */
export function useLessons(range: BusyRange | null, studentId?: string) {
  return useQuery({
    queryKey: [...lessonsKey, studentId ?? "mine", range] as const,
    queryFn: () =>
      unwrap(
        api.GET("/api/lessons", {
          params: {
            query: {
              ...range!,
              ...(studentId ? { student_id: studentId } : {}),
            },
          },
        }),
      ),
    enabled: range !== null,
    placeholderData: keepPreviousData,
  });
}

/** When a lesson of the tutoring fits for both sides, for whoever books it. */
export function useBookingSlots(tutoringId: string, range: BusyRange) {
  return useQuery({
    queryKey: [...lessonsKey, "slots", tutoringId, range] as const,
    queryFn: () =>
      unwrap(
        api.GET("/api/lessons/slots/{tutoring_id}", {
          params: {
            path: { tutoring_id: tutoringId },
            query: { start: range.start, end: range.end, step_minutes: 30 },
          },
        }),
      ),
    placeholderData: keepPreviousData,
  });
}

function useLessonMutation<TVariables>(
  mutationFn: (variables: TVariables) => Promise<LessonOut>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSettled: () => invalidateLessons(queryClient),
  });
}

export function useBookLesson() {
  return useLessonMutation((body: { tutoring_id: string; starts_at: string }) =>
    unwrap(api.POST("/api/lessons", { body })),
  );
}

export function useConfirmLesson() {
  return useLessonMutation((id: string) =>
    unwrap(
      api.POST("/api/lessons/{lesson_id}/confirm", {
        params: { path: { lesson_id: id } },
      }),
    ),
  );
}

export function useCancelLesson() {
  return useLessonMutation(({ id, reason }: { id: string; reason: string }) =>
    unwrap(
      api.POST("/api/lessons/{lesson_id}/cancel", {
        params: { path: { lesson_id: id } },
        body: { reason },
      }),
    ),
  );
}

export function useRescheduleLesson() {
  return useLessonMutation(
    ({ id, starts_at }: { id: string; starts_at: string }) =>
      unwrap(
        api.POST("/api/lessons/{lesson_id}/reschedule", {
          params: { path: { lesson_id: id } },
          body: { starts_at },
        }),
      ),
  );
}

/** Weekly lessons: the same weekday and time; busy weeks come back as skipped. */
export function useBookSeries() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: {
      tutoring_id: string;
      starts_at: string;
      weeks: number;
    }): Promise<SeriesOut> => unwrap(api.POST("/api/lessons/series", { body })),
    onSettled: () => invalidateLessons(queryClient),
  });
}

/** Cancel every lesson of a series still ahead. */
export function useCancelSeries() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      unwrap(
        api.POST("/api/lessons/series/{series_id}/cancel", {
          params: { path: { series_id: id } },
          body: { reason },
        }),
      ),
    onSettled: () => invalidateLessons(queryClient),
  });
}
