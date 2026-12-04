/**
 * Sign-in screen. The `name` and `autoComplete` attributes are the ones password
 * managers (Chrome, Android) expect to offer to save and then fill the fields.
 *
 * "Uncontrolled" fields: instead of one `useState` per field, the form is read on submit
 * with `FormData`. It is shorter, and it also works when the browser fills the fields
 * itself without firing `onChange`.
 */

import type { FormEvent } from "react";

import { useLogin } from "../hooks/useAuth";

export default function LoginPage() {
  const login = useLogin();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    login.mutate({ username: String(data.get("username")).trim(), password: String(data.get("password")) });
  }

  return (
    <main className="login">
      <form className="card login__panel" onSubmit={submit}>
        <h1>ChessOpeningFlex</h1>
        <label className="login__field">
          Identifiant
          <input name="username" autoComplete="username" autoCapitalize="none" autoCorrect="off" spellCheck={false} required autoFocus />
        </label>
        <label className="login__field">
          Mot de passe
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        {/* `role="alert"`: a screen reader reads the message as soon as it appears. */}
        {login.error && (
          <p className="error" role="alert">
            {login.error.message}
          </p>
        )}
        <button className="btn btn--primary" disabled={login.isPending}>
          {login.isPending ? "Connexion…" : "Se connecter"}
        </button>
      </form>
    </main>
  );
}
