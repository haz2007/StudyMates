import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router";

import { meKey } from "./api/auth";
import { setSessionExpiredHandler } from "./api/client";
import { ApiError } from "./api/errors";
import "./index.css";
import { router } from "./router";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      // Client errors (403, 404…) will not fix themselves on a retry.
      retry: (failureCount, error) =>
        !(error instanceof ApiError && error.status < 500) && failureCount < 1,
    },
  },
});

// The refresh token has expired or was revoked: protected pages send to the login page.
setSessionExpiredHandler(() => {
  if (queryClient.getQueryData(meKey)) queryClient.setQueryData(meKey, null);
});

const root = document.getElementById("root");
if (!root) throw new Error("Root element #root not found");

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);
