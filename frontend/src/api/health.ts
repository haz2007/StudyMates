import { useQuery } from "@tanstack/react-query";

import { api } from "./client";
import type { components } from "./schema";

export type Health = components["schemas"]["HealthResponse"];

export async function fetchHealth(): Promise<Health> {
  const { data, error, response } = await api.GET("/api/health");
  if (data) return data;
  // 503 still carries a body that says which check failed.
  if (response.status === 503 && error) return error;
  throw new Error(`Health check failed with status ${response.status}`);
}

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 30_000,
  });
}
