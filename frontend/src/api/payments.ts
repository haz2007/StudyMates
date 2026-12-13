import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "./client";
import { unwrap } from "./errors";
import type { components } from "./schema";

export type Charge = components["schemas"]["ChargeOut"];
const paymentsKey = ["payments"] as const;

export function useCharges(student_id?: string, enabled = true) {
  return useQuery({
    queryKey: [...paymentsKey, student_id],
    enabled,
    queryFn: () =>
      unwrap(api.GET("/api/payments", { params: { query: { student_id } } })),
  });
}

export function useAddCharge(lesson_id: string) {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: (due_on: string | null) =>
      unwrap(
        api.PUT("/api/payments/charges/{lesson_id}", {
          params: { path: { lesson_id } },
          body: { due_on },
        }),
      ),
    onSuccess: () => cache.invalidateQueries({ queryKey: paymentsKey }),
  });
}

export function useRecordPayment(lesson_id: string) {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: (body: { id: string; amount_kopecks: number }) =>
      unwrap(
        api.POST("/api/payments/charges/{lesson_id}/payments", {
          params: { path: { lesson_id } },
          body,
        }),
      ),
    onSuccess: () => cache.invalidateQueries({ queryKey: paymentsKey }),
  });
}

export function useTransferSettings() {
  return useQuery({
    queryKey: [...paymentsKey, "transfer-settings"],
    queryFn: () => unwrap(api.GET("/api/payments/transfer-settings")),
  });
}

export function useSaveTransferSettings() {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: (url: string | null) =>
      unwrap(api.PUT("/api/payments/transfer-settings", { body: { url } })),
    onSuccess: () => cache.invalidateQueries({ queryKey: paymentsKey }),
  });
}

export function useTransferReport(lesson_id: string) {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: (
      action:
        { amount_kopecks: number } | { report_id: string; approved: boolean },
    ) => {
      if ("report_id" in action) {
        return unwrap(
          api.PUT("/api/payments/charges/{lesson_id}/reports/{report_id}", {
            params: { path: { lesson_id, report_id: action.report_id } },
            body: { approved: action.approved },
          }),
        );
      }
      return unwrap(
        api.POST("/api/payments/charges/{lesson_id}/reports", {
          params: { path: { lesson_id } },
          body: action,
        }),
      );
    },
    onSuccess: () => cache.invalidateQueries({ queryKey: paymentsKey }),
  });
}
