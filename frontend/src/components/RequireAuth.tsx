/**
 * Entry guard: shows the app when signed in, the sign-in screen otherwise.
 *
 * There is no `/login` route: the screen replaces the page at the same address, so once
 * signed in one is where one wanted to go, with no redirection to handle.
 */

import type { ReactNode } from "react";

import { useMe } from "../hooks/useAuth";
import LoginPage from "../pages/LoginPage";

export default function RequireAuth({ children }: { children: ReactNode }) {
  const me = useMe();

  // `data` first: once the answer is known, a passing error must not hide the app.
  if (me.data) return me.data.authenticated ? children : <LoginPage />;

  if (me.isError) {
    return (
      <main className="login">
        <div className="card login__panel">
          <p>L'app n'arrive pas à joindre le serveur.</p>
          <button type="button" className="btn" onClick={() => void me.refetch()} disabled={me.isFetching}>
            Réessayer
          </button>
        </div>
      </main>
    );
  }
  return (
    <main className="login">
      <p className="muted">Chargement…</p>
    </main>
  );
}
