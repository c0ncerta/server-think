"use client";

import { ApiError } from "@/lib/api";

interface QueryErrorProps {
  error: unknown;
  fallbackMessage?: string;
}

export function QueryError({ error, fallbackMessage }: QueryErrorProps) {
  let message = fallbackMessage ?? "No se pudo completar la petición. Verifica la conexión con la API.";

  if (error instanceof ApiError) {
    message = error.message;
  } else if (error instanceof Error) {
    message = error.message;
  }

  return (
    <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-300">
      {message}
    </div>
  );
}
