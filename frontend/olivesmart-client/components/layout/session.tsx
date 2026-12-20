"use client";

import { createContext, useContext, type ReactNode } from "react";
import { useQuery } from "@/hooks/use-query";
import { api } from "@/lib/api";
import type { User } from "@/types/domain";

interface Session {
  user?: User;
  error?: unknown;
  loading: boolean;
  isAdmin: boolean;
  /** Reloads the current user after login or a profile change. */
  refresh: () => void;
}

const SessionContext = createContext<Session | null>(null);

/** The current user always comes from `GET /api/users/me`. */
export function SessionProvider({ children }: { children: ReactNode }) {
  const me = useQuery("me", () => api.users.me());
  return (
    <SessionContext
      value={{
        user: me.data,
        error: me.error,
        loading: me.loading,
        isAdmin: me.data?.roles.includes("ADMIN") ?? false,
        refresh: me.reload,
      }}
    >
      {children}
    </SessionContext>
  );
}

export function useSession() {
  const session = useContext(SessionContext);
  if (!session) throw new Error("SessionProvider manquant.");
  return session;
}
