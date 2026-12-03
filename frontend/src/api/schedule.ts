import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import { api } from "./client";
import { unwrap } from "./errors";
import type {
  IcsSourceCreate,
  SourceUpdate,
  TemplateIn,
  TemplateSourceCreate,
} from "./types";

/** `undefined`: the current user's own calendar; otherwise a student's. */
export type CalendarOwner = string | undefined;

const query = (studentId: CalendarOwner) =>
  studentId ? { student_id: studentId } : {};

export const calendarKey = (studentId: CalendarOwner) =>
  ["schedule", studentId ?? "me"] as const;

/** Sources, places or busy blocks changed: refetch everything about calendars. */
function invalidateSchedule(queryClient: QueryClient) {
  void queryClient.invalidateQueries({ queryKey: ["schedule"] });
}

export function useCalendar(studentId: CalendarOwner) {
  return useQuery({
    queryKey: calendarKey(studentId),
    queryFn: () =>
      unwrap(api.GET("/api/schedule", { params: { query: query(studentId) } })),
  });
}

export type BusyRange = { start: string; end: string };

export function useBusy(studentId: CalendarOwner, range: BusyRange | null) {
  return useQuery({
    queryKey: [...calendarKey(studentId), "busy", range] as const,
    queryFn: () =>
      unwrap(
        api.GET("/api/schedule/busy", {
          params: { query: { ...query(studentId), ...range! } },
        }),
      ),
    enabled: range !== null,
    // Keep the old week on screen while the next one loads.
    placeholderData: keepPreviousData,
  });
}

function useScheduleMutation<TVariables, TData>(
  mutationFn: (variables: TVariables) => Promise<TData>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSettled: () => invalidateSchedule(queryClient),
  });
}

export function useCreateTemplate(studentId: CalendarOwner) {
  return useScheduleMutation((body: TemplateSourceCreate) =>
    unwrap(
      api.POST("/api/schedule/sources/template", {
        params: { query: query(studentId) },
        body,
      }),
    ),
  );
}

export function useReplaceTemplate(sourceId: string) {
  return useScheduleMutation((body: TemplateIn) =>
    unwrap(
      api.PUT("/api/schedule/sources/{source_id}/template", {
        params: { path: { source_id: sourceId } },
        body,
      }),
    ),
  );
}

export function useCreateIcs(studentId: CalendarOwner) {
  return useScheduleMutation((body: IcsSourceCreate) =>
    unwrap(
      api.POST("/api/schedule/sources/ics", {
        params: { query: query(studentId) },
        body,
      }),
    ),
  );
}

export function useUpdateSource() {
  return useScheduleMutation(
    ({ id, body }: { id: string; body: SourceUpdate }) =>
      unwrap(
        api.PATCH("/api/schedule/sources/{source_id}", {
          params: { path: { source_id: id } },
          body,
        }),
      ),
  );
}

export function useDeleteSource() {
  return useScheduleMutation((id: string) =>
    unwrap(
      api.DELETE("/api/schedule/sources/{source_id}", {
        params: { path: { source_id: id } },
      }),
    ),
  );
}

export function useSyncSource() {
  return useScheduleMutation((id: string) =>
    unwrap(
      api.POST("/api/schedule/sources/{source_id}/sync", {
        params: { path: { source_id: id } },
      }),
    ),
  );
}

export function useCreatePlace(studentId: CalendarOwner) {
  return useScheduleMutation(
    (body: { name: string; address?: string | null }) =>
      unwrap(
        api.POST("/api/schedule/places", {
          params: { query: query(studentId) },
          body,
        }),
      ),
  );
}

export function useDeletePlace() {
  return useScheduleMutation((id: string) =>
    unwrap(
      api.DELETE("/api/schedule/places/{place_id}", {
        params: { path: { place_id: id } },
      }),
    ),
  );
}
