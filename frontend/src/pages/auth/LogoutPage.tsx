import { useEffect, useRef } from "react";
import { useNavigate } from "react-router";

import { useLogout } from "@/api/auth";
import { Loading } from "@/components/states";

/**
 * /logout: leaving /app first and only then ending the session means no protected
 * page ever renders without a user, so the login page opens without ?next= pointing
 * at the previous user's page.
 */
export function LogoutPage() {
  const logout = useLogout();
  const navigate = useNavigate();
  const started = useRef(false);

  useEffect(() => {
    // StrictMode runs effects twice in development: log out once.
    if (started.current) return;
    started.current = true;
    void logout
      .mutateAsync()
      .catch(() => undefined)
      .then(() => navigate("/login", { replace: true }));
  }, [logout, navigate]);

  return <Loading label="Выходим…" />;
}
