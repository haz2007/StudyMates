import { useMe } from "@/api/auth";
import type { Me } from "@/api/types";

/** The logged-in user. Only for components rendered under RequireAuth. */
export function useCurrentUser(): Me {
  const { data } = useMe();
  if (!data) throw new Error("useCurrentUser() outside of RequireAuth");
  return data;
}
