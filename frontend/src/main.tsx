/**
 * Entry point: mounts React in #root with the providers the components rely on: the
 * React Query cache, the router, and the settings shared by every screen.
 */

import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import App from "./App";
import RequireAuth from "./components/RequireAuth";
import SettingsProvider from "./components/SettingsProvider";
import { signOutIfUnauthorized } from "./hooks/useAuth";
import "./index.css";

/**
 * `QueryCache` and `MutationCache` receive the errors of every read and every write: one
 * place to react to an expired session, rather than in each component. The arrow reads
 * `queryClient` when the error happens, well after it was created.
 */
const onError = (error: unknown) => signOutIfUnauthorized(queryClient, error);

const queryClient: QueryClient = new QueryClient({
  queryCache: new QueryCache({ onError }),
  mutationCache: new MutationCache({ onError }),
  defaultOptions: { queries: { staleTime: 10_000, retry: 1 } },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <RequireAuth>
          <SettingsProvider>
            <App />
          </SettingsProvider>
        </RequireAuth>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);

// Offline shell and "install on home screen". Production only: in development
// a service worker would serve stale modules.
if (import.meta.env.PROD && "serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    void navigator.serviceWorker.register("/sw.js");
  });
}
