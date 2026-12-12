"use client";

import type { ReactNode } from "react";
import { useRequireRole } from "@/lib/auth";
import { AppHeader } from "@/components/aat/app-header";

const meniu = [
  { href: "/conducere/live", eticheta: "Vedere live" },
  { href: "/conducere", eticheta: "Rapoarte" },
];

export default function LayoutConducere({ children }: { children: ReactNode }) {
  const { user, allowed } = useRequireRole("conducere");

  if (!allowed) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-muted-foreground">
        Se verifică accesul…
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F3F5F8] text-navy">
      <AppHeader user={user} meniu={meniu} acasa="/conducere" />
      {children}
    </div>
  );
}