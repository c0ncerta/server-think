"use client";

import { useSession } from "next-auth/react";

export function useAdminSession() {
  const { data: session, status, update } = useSession();
  const isAdmin = status === "authenticated" && session?.user?.isAdmin === true;

  return {
    session,
    status,
    update,
    isAdmin,
  };
}
