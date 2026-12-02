import {
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import { api } from "./client";
import { unwrap } from "./errors";
import type { GuardianPermissions, UpdateTutoringRequest } from "./types";

export const studentKey = (id: string) => ["students", id] as const;
export const childrenKey = ["children"] as const;
export const tutorStudentsKey = ["tutor-students"] as const;

/** Anything about family links changed: refetch every list that shows them. */
function invalidateFamily(queryClient: QueryClient) {
  for (const key of [["students"], childrenKey, tutorStudentsKey, ["me"]]) {
    void queryClient.invalidateQueries({ queryKey: key });
  }
}

export function useStudent(id: string | undefined) {
  return useQuery({
    queryKey: studentKey(id ?? ""),
    queryFn: () =>
      unwrap(
        api.GET("/api/students/{student_id}", {
          params: { path: { student_id: id ?? "" } },
        }),
      ),
    enabled: Boolean(id),
  });
}

export function useUpdateStudent(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: { full_name?: string; birth_date?: string | null }) =>
      unwrap(
        api.PATCH("/api/students/{student_id}", {
          params: { path: { student_id: id } },
          body,
        }),
      ),
    onSuccess: (student) => {
      queryClient.setQueryData(studentKey(id), student);
      invalidateFamily(queryClient);
    },
  });
}

export function useChildren(enabled = true) {
  return useQuery({
    queryKey: childrenKey,
    queryFn: () => unwrap(api.GET("/api/children")),
    enabled,
  });
}

export function useCreateChild() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: { full_name: string; birth_date?: string | null }) =>
      unwrap(api.POST("/api/children", { body })),
    onSuccess: () => invalidateFamily(queryClient),
  });
}

export function useTutorStudents(enabled = true) {
  return useQuery({
    queryKey: tutorStudentsKey,
    queryFn: () => unwrap(api.GET("/api/tutor/students")),
    enabled,
  });
}

export function useUpdateTutoring() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: UpdateTutoringRequest & { id: string }) =>
      unwrap(
        api.PATCH("/api/tutor/students/{tutoring_id}", {
          params: { path: { tutoring_id: id } },
          body,
        }),
      ),
    onSuccess: () => invalidateFamily(queryClient),
  });
}

export function useConsent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (linkId: string) =>
      unwrap(
        api.POST("/api/guardian-links/{link_id}/consent", {
          params: { path: { link_id: linkId } },
        }),
      ),
    onSuccess: () => invalidateFamily(queryClient),
  });
}

export function useUpdateGuardianLink() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      linkId,
      permissions,
    }: {
      linkId: string;
      permissions: GuardianPermissions;
    }) =>
      unwrap(
        api.PATCH("/api/guardian-links/{link_id}", {
          params: { path: { link_id: linkId } },
          body: { permissions },
        }),
      ),
    onSuccess: () => invalidateFamily(queryClient),
  });
}

export function useRevokeGuardianLink() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (linkId: string) =>
      unwrap(
        api.DELETE("/api/guardian-links/{link_id}", {
          params: { path: { link_id: linkId } },
        }),
      ),
    onSuccess: () => invalidateFamily(queryClient),
  });
}
