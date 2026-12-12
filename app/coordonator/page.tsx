"use client";

import Link from "next/link";
import { Activity, CalendarDays, TriangleAlert, Users } from "lucide-react";
import { PageHero } from "@/components/aat/page-hero";
import { useDateReale } from "@/lib/date-reale";
import { dataLunga, interval } from "@/lib/format";
import { chipStatus, etichetaStatus, statusProgramare } from "@/lib/status";

export default function PanouCoordonator() {
  const { programAzi, live, nrExceptiiInAsteptare, incarcat } = useDateReale();
  const active = programAzi.filter((p) => p.session?.status === "ACTIVA").length;
  const disponibili = live?.therapists.filter((t) => t.state === "LIBER").length ?? 0;
  const neincepute = live?.therapists.filter((t) => t.state === "PROGRAMAT_NEINCEPUT").length ?? 0;
  const azi = dataLunga(new Date()).toUpperCase();

  const carduri = [
    {
      titlu: "Programări astăzi",
      valoare: programAzi.length,
      href: "/coordonator/programari",
      link: "Vezi programul →",
      Icon: CalendarDays,
      ico: "bg-sky-50 text-primary",
    },
    {
      titlu: "Ședințe active",
      valoare: active,
      href: "/coordonator/live?filtru=active",
      link: neincepute ? `${neincepute} programate, nepornite →` : "Vezi cine e în ședință →",
      Icon: Activity,
      ico: "bg-emerald-50 text-emerald-700",
      culoare: "text-primary",
    },
    {
      titlu: "Terapeuți disponibili",
      valoare: disponibili,
      href: "/coordonator/live?filtru=disponibili",
      link: "Vezi cine e liber →",
      Icon: Users,
      ico: "bg-slate-100 text-slate-600",
    },
    {
      titlu: "Aprobări în așteptare",
      valoare: nrExceptiiInAsteptare,
      href: "/coordonator/aprobari",
      link: "Verifică acum →",
      Icon: TriangleAlert,
      ico: "bg-orange-50 text-brand-orange-dark",
      culoare: "text-brand-orange-dark",
      avertizare: true,
    },
  ];

  return (
    <>
      <PageHero
        eticheta={azi}
        titlu={
          <>
            Azi ai <span className="text-brand-orange">{programAzi.length} programări</span>.
          </>
        }
        subtitlu={`${active} ședințe sunt în desfășurare, iar ${nrExceptiiInAsteptare} cazuri așteaptă aprobarea ta.`}
      />

      <main className="mx-auto -mt-[88px] max-w-[1240px] px-6 pb-14 md:px-10">
        <div className="grid grid-cols-1 gap-[18px] sm:grid-cols-2 lg:grid-cols-4">
          {carduri.map((c) => {
            const Icon = c.Icon;
            return (
              <Link
                key={c.titlu}
                href={c.href}
                className={`card-3d flex flex-col gap-3.5 rounded-2xl px-6 py-[22px] text-navy ${
                  c.avertizare ? "card-3d-warn border-t-[5px] border-t-brand-orange pt-[18px]" : ""
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-slate-500">{c.titlu}</span>
                  <span className={`icon-3d flex size-10 items-center justify-center rounded-xl ${c.ico}`}>
                    <Icon className="size-[18px]" />
                  </span>
                </div>
                <div className={`font-display text-[42px] font-extrabold leading-none ${c.culoare ?? ""}`}>{c.valoare}</div>
                <div className={`text-[13px] font-semibold ${c.avertizare ? "text-brand-orange-dark" : "text-primary"}`}>{c.link}</div>
              </Link>
            );
          })}
        </div>

        <section className="mt-7 overflow-hidden rounded-2xl border border-[#E3E8EF] bg-white">
          <div className="flex items-center justify-between gap-3 px-6 py-5">
            <h2 className="font-display text-xl font-extrabold">Programul de azi</h2>
            <Link href="/coordonator/programari" className="text-sm font-bold text-primary hover:text-navy">
              Vezi tot →
            </Link>
          </div>
          {programAzi.length === 0 ? (
            <p className="px-6 pb-8 text-slate-500">
              {incarcat ? "Nicio programare azi. Încarcă orarul din pagina Programări." : "Se încarcă…"}
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-[15px]">
                <thead>
                  <tr className="border-y border-[#E3E8EF] bg-[#F7F9FB] text-left text-xs font-bold tracking-[0.12em] text-slate-500">
                    <th className="w-[14%] px-6 py-3">ORA</th>
                    <th className="w-[18%] px-3 py-3">COPIL</th>
                    <th className="w-[18%] px-3 py-3">TERAPEUT</th>
                    <th className="w-[20%] px-3 py-3">TIP</th>
                    <th className="w-[30%] px-3 py-3 pr-6">STATUS</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EEF1F5]">
                  {programAzi.map((p) => {
                    const st = statusProgramare(p);
                    return (
                      <tr key={p.id} className={`transition hover:bg-[#F2F8FD] ${st === "anulata" ? "text-slate-400" : ""}`}>
                        <td className="px-6 py-3.5 tabular-nums">{interval(p.start_planned, p.end_planned)}</td>
                        <td className="px-3 py-3.5 font-bold">{p.child_name}</td>
                        <td className="px-3 py-3.5">{p.therapist_name}</td>
                        <td className="px-3 py-3.5 text-slate-500">{p.is_group ? `Grup (${p.group_children.join(" + ")})` : "Individuală"}</td>
                        <td className="px-3 py-3.5 pr-6">
                          <div className="flex flex-wrap gap-1.5">
                            <span className={`rounded-full px-3 py-1 text-[13px] font-bold ${chipStatus[st]}`}>{etichetaStatus[st]}</span>
                            {(p.session?.pending_review.length ?? 0) > 0 && (
                              <span className="rounded-full bg-orange-50 px-3 py-1 text-[13px] font-bold text-brand-orange-dark">
                                De aprobat
                              </span>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </main>
    </>
  );
}
