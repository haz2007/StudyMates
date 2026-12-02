import { Navigate, Outlet, useLocation, useSearchParams } from "react-router";

import { useMe } from "@/api/auth";
import { Loading, QueryError } from "@/components/states";
import { CurrentUserContext } from "@/features/currentUser";
import { safeNext, withNext } from "@/features/redirect";

/** Pages under /app: a guest goes to the login page and comes back afterwards. */
export function RequireAuth() {
  const { data: me, isPending, error, refetch } = useMe();
  const location = useLocation();

  if (isPending) return <Loading />;
  if (error) {
    return (
      <div className="mx-auto max-w-md p-4">
        <QueryError error={error} onRetry={() => void refetch()} />
      </div>
    );
  }
  if (!me) {
    const here = location.pathname + location.search;
    return <Navigate to={withNext("/login", here)} replace />;
  }
  return (
    <CurrentUserContext value={me}>
      <Outlet />
    </CurrentUserContext>
  );
}

/** Login and registration: a logged-in user goes straight on. */
export function GuestOnly() {
  const { data: me, isPending } = useMe();
  const [params] = useSearchParams();

  if (isPending) return <Loading />;
  if (me) return <Navigate to={safeNext(params.get("next"))} replace />;
  return <Outlet />;
}
