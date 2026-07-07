"use client";

import { Suspense } from "react";

import { AdminAccessPanel } from "@/components/features/admin/AdminAccessPanel";

export default function AccessPage() {
  return (
    <Suspense
      fallback={
        <section className="mx-auto flex min-h-[70vh] items-center justify-center px-4 text-sm text-text-secondary">
          Cargando acceso...
        </section>
      }
    >
      <AdminAccessPanel />
    </Suspense>
  );
}
