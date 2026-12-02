import {
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import { api } from "./client";
import { ApiError, unwrap } from "./errors";
import type { Me, RegisterRequest, Role, UpdateMeRequest } from "./types";

export const meKey = ["me"] as const;

/** The logged-in user, or null for a guest. */
export async function fetchMe(): Promise<Me | null> {
  try {
    return await unwrap(api.GET("/api/me"));
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}

export function useMe() {
  return useQuery({ queryKey: meKey, queryFn: fetchMe, staleTime: 60_000 });
}

/**
 * Switch the cached user (null after logout) and forget everything cached for the
 * previous one. The user is set first: RequireAuth reacts to it and unmounts the pages
 * whose data is being removed.
 */
export function startSession(queryClient: QueryClient, me: Me | null) {
  queryClient.setQueryData(meKey, me);
  queryClient.removeQueries({
    predicate: (query) => query.queryKey[0] !== meKey[0],
  });
}

export function useLogin() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      unwrap(api.POST("/api/auth/login", { body })),
    onSuccess: (me) => startSession(queryClient, me),
  });
}

export function useRegister() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: RegisterRequest) =>
      unwrap(api.POST("/api/auth/register", { body })),
    onSuccess: (me) => startSession(queryClient, me),
  });
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/api/auth/logout")),
    // Even if the server is unreachable, the person wants to be logged out here.
    onSettled: () => startSession(queryClient, null),
  });
}

export function useRequestPasswordReset() {
  return useMutation({
    mutationFn: (email: string) =>
      unwrap(api.POST("/api/auth/password-reset/request", { body: { email } })),
  });
}

export function useConfirmPasswordReset() {
  return useMutation({
    mutationFn: (body: { token: string; password: string }) =>
      unwrap(api.POST("/api/auth/password-reset/confirm", { body })),
  });
}

export function useUpdateMe() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: UpdateMeRequest) =>
      unwrap(api.PATCH("/api/me", { body })),
    onSuccess: (me) => {
      queryClient.setQueryData(meKey, me);
      // A changed name or birth date shows up in student cards too.
      void queryClient.invalidateQueries({
        predicate: (query) => query.queryKey[0] !== meKey[0],
      });
    },
  });
}

export function useAddRole() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: { role: Role; birth_date?: string | null }) =>
      unwrap(api.POST("/api/me/roles", { body })),
    onSuccess: (me) => queryClient.setQueryData(meKey, me),
  });
}
