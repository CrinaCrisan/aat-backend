"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { logout, roleLabel, type User } from "@/lib/auth";

export type NavItem = { href: string; eticheta: string; badge?: number };

export function AppHeader({ user, meniu, acasa }: { user: User | null; meniu: NavItem[]; acasa: string }) {
  const pathname = usePathname();
  const router = useRouter();
  const initiale = user?.name
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  function iesire() {
    logout();
    router.replace("/login");
  }

  return (
    <header className="border-b border-white/10 bg-navy">
      <div className="mx-auto flex max-w-[1240px] flex-wrap items-center gap-x-9 gap-y-3 px-6 py-3 md:px-10">
        <Link href={acasa} className="shrink-0">
          <Image src="/logo.png" alt="Autism Transilvania" width={87} height={46} priority className="h-[46px] w-auto" />
        </Link>
        <nav className="flex flex-wrap gap-1.5">
          {meniu.map((m) => {
            const activ = m.href === acasa ? pathname === m.href : pathname.startsWith(m.href);
            return (
              <Link
                key={m.href}
                href={m.href}
                className={`flex items-center gap-2 rounded-[10px] border-b-[3px] px-4 py-2.5 text-[15px] font-semibold transition ${
                  activ
                    ? "border-brand-orange bg-navy-soft text-white"
                    : "border-transparent text-slate-300 hover:bg-navy-soft hover:text-white"
                }`}
              >
                {m.eticheta}
                {m.badge ? (
                  <span className="rounded-full bg-brand-orange px-2 text-xs font-bold text-navy">{m.badge}</span>
                ) : null}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto flex items-center gap-3.5">
          <div className="text-right leading-tight">
            <div className="text-[15px] font-bold text-white">{user?.name}</div>
            <div className="text-[13px] text-slate-400">{user && roleLabel[user.role]}</div>
          </div>
          <span
            aria-hidden="true"
            className="flex size-11 items-center justify-center rounded-full bg-[#F39A35] text-[15px] font-extrabold text-navy"
          >
            {initiale}
          </span>
          <button
            type="button"
            onClick={iesire}
            className="h-[42px] rounded-[10px] border border-white/30 px-[18px] text-[15px] font-semibold text-white transition hover:bg-white/10"
          >
            Ieși
          </button>
        </div>
      </div>
    </header>
  );
}