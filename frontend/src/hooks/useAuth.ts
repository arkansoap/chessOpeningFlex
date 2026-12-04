/**
 * Sign-in hooks. The whole app reads the same cached value, `authKeys.me`: signing in,
 * signing out or losing one's session all come down to writing into that slot.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { QueryClient } from "@tanstack/react-query";

import * as authApi from "../api/auth";
import { ApiError } from "../api/client";
import type { Me } from "../api/types";
import { authKeys } from "./keys";

const SIGNED_OUT: Me = { authenticated: false, username: "" };

/**
 * `staleTime: Infinity`: the state does not go stale by itself, only the events below
 * change it. The server uses this call, made when the app opens, to extend the session.
 */
export function useMe() {
  return useQuery({ queryKey: authKeys.me, queryFn: authApi.getMe, staleTime: Infinity });
}

export function useLogin() {
  const client = useQueryClient();
  return useMutation({
    // A mutation takes one argument: an object, destructured here.
    mutationFn: ({ username, password }: { username: string; password: string }) =>
      authApi.login(username, password),
    onSuccess: (me) => client.setQueryData(authKeys.me, me),
  });
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: authApi.logout,
    onSuccess: () => {
      // The order matters: first show the sign-in screen, then empty the rest of the
      // cache, so that no data stays in memory on a shared device.
      client.setQueryData(authKeys.me, SIGNED_OUT);
      client.removeQueries({ predicate: (query) => query.queryKey[0] !== authKeys.me[0] });
    },
  });
}

/** Plugged in main.tsx on every request: a 401 brings back the sign-in screen. */
export function signOutIfUnauthorized(client: QueryClient, error: unknown) {
  if (error instanceof ApiError && error.status === 401) client.setQueryData(authKeys.me, SIGNED_OUT);
}
