import { createContext, useContext } from "react";

import type { Me } from "@/api/types";

/**
 * The logged-in user, provided by RequireAuth. Pages read it from context instead of
 * the query cache, so the whole tree sees one consistent value: when the session ends,
 * RequireAuth redirects before any page can render without a user.
 */
export const CurrentUserContext = createContext<Me | null>(null);

/** The logged-in user. Only for components rendered under RequireAuth. */
export function useCurrentUser(): Me {
  const me = useContext(CurrentUserContext);
  if (!me) throw new Error("useCurrentUser() outside of RequireAuth");
  return me;
}
