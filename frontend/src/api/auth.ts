/** Calls to /api/auth (signing in to the app). */

import { api } from "./client";
import type { Me } from "./types";

export const getMe = () => api<Me>("/auth/me");

export const login = (username: string, password: string) =>
  api<Me>("/auth/login", { method: "POST", json: { username, password } });

export const logout = () => api<void>("/auth/logout", { method: "POST" });
