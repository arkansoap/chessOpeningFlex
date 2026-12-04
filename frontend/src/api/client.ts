/**
 * Small HTTP client on top of `fetch`.
 *
 * One generic function, `api<T>()`: `<T>` is the type expected back, given by the
 * caller (see games.ts). HTTP errors become an `ApiError` carrying the `detail` sent by
 * Django, shown as it is to the user.
 *
 * The session travels in a cookie that the browser attaches by itself and that scripts
 * cannot read. For writes Django also wants a token (CSRF) copied into a header: another
 * site can make a request leave with our cookies, but cannot read that token.
 */

/** Read at each call: Django changes the token on sign-in. */
function csrfToken(): string {
  return document.cookie.match(/(?:^|;\s*)chess_csrftoken=([^;]+)/)?.[1] ?? "";
}

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(status: number, detail: unknown) {
    super(typeof detail === "string" ? detail : `Erreur HTTP ${status}`);
    this.status = status;
    this.detail = detail;
  }
}

export type Params = Record<string, string | number | boolean | null | undefined>;

interface Options extends Omit<RequestInit, "body"> {
  /** Object serialised as JSON and sent as the request body. */
  json?: unknown;
  /** Raw text sent as the request body: a PGN file travels as it is. */
  text?: string;
  /** Query string; empty values are left out. */
  params?: Params;
}

function queryString(params: Params | undefined): string {
  const query = new URLSearchParams();
  for (const [name, value] of Object.entries(params ?? {})) {
    if (value !== undefined && value !== null && value !== "") query.set(name, String(value));
  }
  const text = query.toString();
  return text ? `?${text}` : "";
}

export async function api<T>(path: string, { json, text, params, ...init }: Options = {}): Promise<T> {
  const response = await fetch(`/api${path}${queryString(params)}`, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(json !== undefined && { "Content-Type": "application/json" }),
      ...(text !== undefined && { "Content-Type": "text/plain" }),
      ...(init.method && init.method !== "GET" && { "X-CSRFToken": csrfToken() }),
    },
    body: json !== undefined ? JSON.stringify(json) : text,
  });

  if (response.status === 204) return undefined as T;

  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body && typeof body === "object" && "detail" in body ? body.detail : body;
    throw new ApiError(response.status, detail);
  }
  return body as T;
}

/** Message of a failed request, fit to be shown. `null` when there is no error. */
export function errorMessage(error: unknown): string | null {
  if (!error) return null;
  if (error instanceof ApiError) return error.message;
  // `fetch` itself only fails when the server could not be reached.
  if (error instanceof TypeError) return "Serveur injoignable.";
  return "Une erreur est survenue.";
}
