import {
  useMutation,
  useQueries,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { api } from "./client";
import { unwrap } from "./errors";
import type { components } from "./schema";

export type Charge = components["schemas"]["ChargeOut"];
const paymentsKey = ["payments"] as const;

function chargesQuery(student_id?: string) {
  return {
    queryKey: [...paymentsKey, student_id],
    queryFn: () =>
      unwrap(api.GET("/api/payments", { params: { query: { student_id } } })),
  };
}

export function useCharges(student_id?: string, enabled = true) {
  return useQuery({ ...chargesQuery(student_id), enabled });
}

export function useChildrenCharges(studentIds: string[]) {
  return useQueries({ queries: studentIds.map((id) => chargesQuery(id)) });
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
    mutationFn: (body: components["schemas"]["TransferSettings"]) =>
      unwrap(api.PUT("/api/payments/transfer-settings", { body })),
    onSuccess: () => cache.invalidateQueries({ queryKey: paymentsKey }),
  });
}

function encodeScreenshot(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Не удалось прочитать скриншот."));
    reader.onload = () => {
      const encoded =
        typeof reader.result === "string"
          ? reader.result.split(",", 2)[1]
          : undefined;
      if (encoded) resolve(encoded);
      else reject(new Error("Не удалось прочитать скриншот."));
    };
    reader.readAsDataURL(file);
  });
}

export function useTransferReport(lesson_id: string) {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: async (
      action:
        | { amount_kopecks: number; screenshot?: File }
        | { report_id: string; approved: boolean },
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
          body: {
            amount_kopecks: action.amount_kopecks,
            screenshot: action.screenshot
              ? await encodeScreenshot(action.screenshot)
              : null,
          },
        }),
      );
    },
    onSuccess: () => cache.invalidateQueries({ queryKey: paymentsKey }),
  });
}
