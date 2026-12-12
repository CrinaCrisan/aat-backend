"use client";

import { useEffect, useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import { useRequireRole } from "@/lib/auth";
import { AppHeader } from "@/components/aat/app-header";

const meniu = [
  { href: "/coordonator", eticheta: "Panou general" },
  { href: "/coordonator/programari", eticheta: "Programări" },
  { href: "/coordonator/live", eticheta: "Vedere live" },
  { href: "/coordonator/aprobari", eticheta: "Aprobări" },
  { href: "/coordonator/planificare", eticheta: "Planificare" },
  { href: "/coordonator/resurse", eticheta: "Resurse" },
];

export default function LayoutCoordonator({ children }: { children: ReactNode }) {
  const { user, allowed } = useRequireRole("coordonator");
  const token = user?.token;
  const [inAsteptare, setInAsteptare] = useState(0);

  useEffect(() => {
    if (!token) return;
    const incarca = () => api<unknown[]>("/exceptions", {}, token).then((l) => setInAsteptare(l.length)).catch(() => {});
    incarca();
    const id = setInterval(incarca, 10000);
    return () => clearInterval(id);
  }, [token]);

  if (!allowed) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-muted-foreground">
        Se verifică accesul…
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F3F5F8] text-navy">
      <AppHeader user={user} meniu={meniu.map((m) => (m.href.endsWith("aprobari") ? { ...m, badge: inAsteptare } : m))} acasa="/coordonator" />
      {children}
    </div>
  );
}