import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "./client";
import { unwrap } from "./errors";
import type {
  GuardianInvitationCreate,
  StudentInvitationCreate,
} from "./types";

export const invitationsKey = ["invitations"] as const;

export function useInvitations() {
  return useQuery({
    queryKey: invitationsKey,
    queryFn: () => unwrap(api.GET("/api/invitations")),
  });
}

export function useCreateInvitation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: StudentInvitationCreate | GuardianInvitationCreate) =>
      unwrap(api.POST("/api/invitations", { body })),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: invitationsKey }),
  });
}

export function useRevokeInvitation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(
        api.DELETE("/api/invitations/{invitation_id}", {
          params: { path: { invitation_id: id } },
        }),
      ),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: invitationsKey }),
  });
}

/** A new link for an invitation not accepted yet, mailed again; the old link dies. */
export function useResendInvitation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(
        api.POST("/api/invitations/{invitation_id}/resend", {
          params: { path: { invitation_id: id } },
        }),
      ),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: invitationsKey }),
  });
}

/** What an invitation offers. Works for guests too. */
export function useInvitationPreview(token: string) {
  return useQuery({
    queryKey: ["invitation-preview", token],
    queryFn: () =>
      unwrap(api.POST("/api/invitations/lookup", { body: { token } })),
    retry: false,
  });
}

export function useAcceptInvitation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: { token: string; student_id?: string | null }) =>
      unwrap(api.POST("/api/invitations/accept", { body })),
    // Accepting may add a role and new links: refresh everything.
    onSuccess: () => queryClient.invalidateQueries(),
  });
}
