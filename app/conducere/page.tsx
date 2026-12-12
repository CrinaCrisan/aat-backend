"use client";

import { useEffect, useState } from "react";
import { CalendarOff, Download } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, download, errorMessage } from "@/lib/api";
import { useUser } from "@/lib/auth";
import { ZILE, dataScurta, interval, ore, ziIso } from "@/lib/format";
import type { CopilApi, TerapeutApi } from "@/lib/types";

type Perioada = "zi" | "saptamana" | "luna" | "an";

type Rand = {
  appointment_id: number;
  date: string;
  planned_start: string;
  planned_end: string;
  child: string;
  therapist: string;
  type: string;
  status: string;
  status_label: string;
  reason: string | null;
  planned_minutes: number;
  done: boolean;
  start_real: string | null;
  end_real: string | null;
  end_real_recorded: string | null;
  real_minutes: number | null;
  needs_review: boolean;
  review_reasons: string[];
  start_delay: number | null;
  start_delay_cause: string | null;
  parent_delay: number | null;
};

type Sumar = {
  id: number;
  name: string;
  appointments: number;
  done: number;
  needs_review: number;
  cancelled_family: number;
  cancelled_association: number;
  absent: number;
  not_done: number;
  planned_minutes_done: number;
  real_minutes: number;
  activity_minutes?: number;
  activities_done?: number;
  group_sessions?: number;
  target_therapy_minutes?: number | null;
  therapy_hours_per_day?: number | null;
  working_days?: number;
};

type Raport = {
  totals: {
    appointments: number;
    done: number;
    needs_review: number;
    cancelled_family: number;
    cancelled_association: number;
    absent: number;
    not_done: number;
    planned_minutes_done: number;
    real_minutes: number;
    therapist_activity_minutes: number;
    days_off: number;
  };
  therapists: Sumar[];
  children: Sumar[];
  rows: Rand[];
  days_off: { date: string; weekday: number; type_label: string; therapist: string | null; note: string | null }[];
};

const etichetaPerioada: Record<Perioada, string> = { zi: "Zi", saptamana: "Săptămână", luna: "Lună", an: "An" };

const culoare: Record<string, string> = {
  EFECTUAT: "bg-emerald-50 text-emerald-700",
  PLANIFICAT: "bg-slate-100 text-slate-700",
  ANULAT_FAMILIE: "bg-slate-100 text-slate-500",
  ANULAT_ASOCIATIE: "bg-slate-100 text-slate-500",
  ABSENT: "bg-rose-50 text-rose-700",
};

const selectClass =
  "h-9 w-full rounded-md border border-input bg-white px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50";

const zi = (s: string) => new Date(s + "T00:00:00Z");
const iso = (d: Date) => d.toISOString().slice(0, 10);

function interval_(p: Perioada, ref: string): [string, string] {
  const d = zi(ref);
  if (p === "zi") return [ref, ref];
  if (p === "saptamana") {
    const start = new Date(d);
    start.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7));
    const sfarsit = new Date(start);
    sfarsit.setUTCDate(start.getUTCDate() + 6);
    return [iso(start), iso(sfarsit)];
  }
  if (p === "luna") {
    return [iso(new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1))), iso(new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)))];
  }
  return [`${d.getUTCFullYear()}-01-01`, `${d.getUTCFullYear()}-12-31`];
}

export default function Rapoarte() {
  const token = useUser().user?.token;
  const [perioada, setPerioada] = useState<Perioada>("luna");
  const [ref, setRef] = useState(() => ziIso());
  const [copil, setCopil] = useState("");
  const [terapeut, setTerapeut] = useState("");
  const [copii, setCopii] = useState<CopilApi[]>([]);
  const [terapeuti, setTerapeuti] = useState<TerapeutApi[]>([]);
  const [raport, setRaport] = useState<Raport | null>(null);
  const [exportez, setExportez] = useState(false);

  const [start, sfarsit] = interval_(perioada, ref || ziIso());
  const query = `from=${start}&to=${sfarsit}${copil ? `&child=${copil}` : ""}${terapeut ? `&therapist=${terapeut}` : ""}`;

  useEffect(() => {
    if (!token) return;
    Promise.all([api<CopilApi[]>("/children", {}, token), api<TerapeutApi[]>("/therapists", {}, token)])
      .then(([c, t]) => {
        setCopii(c);
        setTerapeuti(t);
      })
      .catch(() => {});
  }, [token]);

  useEffect(() => {
    if (!token) return;
    let anulat = false;
    api<Raport>(`/reports/data?${query}`, {}, token)
      .then((r) => !anulat && setRaport(r))
      .catch((e) => !anulat && toast.error(errorMessage(e)));
    return () => {
      anulat = true;
    };
  }, [token, query]);

  async function exporta() {
    setExportez(true);
    try {
      await download(`/reports/export.xlsx?${query}`, `raport-aat-${start}-${sfarsit}.xlsx`, token);
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setExportez(false);
    }
  }

  const t = raport?.totals;
  const carduri = t
    ? [
        { titlu: "Programări", valoare: String(t.appointments) },
        { titlu: "Ședințe efectuate", valoare: String(t.done), detaliu: t.needs_review ? `${t.needs_review} de verificat` : "câte una pe copil" },
        { titlu: "Anulări", valoare: String(t.cancelled_family + t.cancelled_association), detaliu: `${t.cancelled_family} de familie` },
        { titlu: "Absențe", valoare: String(t.absent), detaliu: t.not_done ? `+${t.not_done} fără start` : undefined },
        { titlu: "Minute planificate", valoare: String(t.planned_minutes_done), detaliu: `${ore(t.planned_minutes_done)} (ședințe efectuate)` },
        { titlu: "Minute reale", valoare: String(t.real_minutes), detaliu: ore(t.real_minutes), accent: true },
        { titlu: "Activitate terapeuți", valoare: ore(t.therapist_activity_minutes), detaliu: "grupul se numără o dată" },
      ]
    : [];

  return (
    <main className="p-6 md:p-10">
      <div className="mx-auto max-w-[1240px]">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold">Rapoarte</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Interval: {dataScurta(start)} – {dataScurta(sfarsit)}. Aceleași cifre ca în exportul Excel.
            </p>
          </div>
          <Button onClick={exporta} disabled={exportez}>
            <Download className="size-4" /> {exportez ? "Se generează…" : "Exportă în Excel"}
          </Button>
        </div>

        <Card className="mt-6">
          <CardContent className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
            <div className="space-y-1.5">
              <span className="text-sm font-medium">Perioadă</span>
              <div className="flex rounded-md border border-input p-0.5">
                {(Object.keys(etichetaPerioada) as Perioada[]).map((p) => (
                  <button
                    key={p}
                    onClick={() => setPerioada(p)}
                    className={`flex-1 rounded px-2 py-1 text-sm font-medium transition ${perioada === p ? "bg-primary text-primary-foreground" : "text-slate-600 hover:text-primary"}`}
                  >
                    {etichetaPerioada[p]}
                  </button>
                ))}
              </div>
            </div>
            <div className="space-y-1.5">
              <label htmlFor="ref" className="text-sm font-medium">
                Dată de referință
              </label>
              <Input id="ref" type="date" value={ref} onChange={(e) => setRef(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="copil" className="text-sm font-medium">
                Copil
              </label>
              <select id="copil" className={selectClass} value={copil} onChange={(e) => setCopil(e.target.value)}>
                <option value="">Toți copiii</option>
                {copii.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.full_name}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <label htmlFor="terapeut" className="text-sm font-medium">
                Terapeut
              </label>
              <select id="terapeut" className={selectClass} value={terapeut} onChange={(e) => setTerapeut(e.target.value)}>
                <option value="">Toți terapeuții</option>
                {terapeuti.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.full_name}
                  </option>
                ))}
              </select>
            </div>
          </CardContent>
        </Card>

        <div className="mt-6 grid grid-cols-2 gap-4 md:grid-cols-4 lg:grid-cols-7">
          {carduri.map((c) => (
            <Card key={c.titlu}>
              <CardContent>
                <div className={`text-3xl font-semibold tabular-nums ${c.accent ? "text-primary" : ""}`}>{c.valoare}</div>
                <div className="mt-1 text-sm text-muted-foreground">{c.titlu}</div>
                {c.detaliu && <div className="text-xs text-muted-foreground">{c.detaliu}</div>}
              </CardContent>
            </Card>
          ))}
        </div>

        {raport && raport.therapists.length > 0 && (
          <Card className="mt-6">
            <CardHeader>
              <CardTitle>Pe terapeut</CardTitle>
              <CardDescription>Ședințe = câte una pe copil; ore de activitate = intervalul grupului se numără o singură dată.</CardDescription>
            </CardHeader>
            <CardContent className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[860px] text-sm">
                  <thead className="border-y bg-slate-50 text-left text-xs text-muted-foreground">
                    <tr>
                      <th className="px-6 py-2 font-medium">Terapeut</th>
                      <th className="px-3 py-2 text-right font-medium">Programări</th>
                      <th className="px-3 py-2 text-right font-medium">Efectuate</th>
                      <th className="px-3 py-2 text-right font-medium">Anulări / absențe</th>
                      <th className="px-3 py-2 text-right font-medium">Min. planificate</th>
                      <th className="px-3 py-2 text-right font-medium">Min. reale</th>
                      <th className="px-3 py-2 text-right font-medium">Ore activitate</th>
                      <th className="px-6 py-2 text-right font-medium">Țintă (normă)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {raport.therapists.map((x) => (
                      <tr key={x.id}>
                        <td className="px-6 py-2.5 font-medium">{x.name}</td>
                        <td className="px-3 py-2.5 text-right tabular-nums">{x.appointments}</td>
                        <td className="px-3 py-2.5 text-right tabular-nums">
                          {x.done}
                          {x.group_sessions ? <span className="text-muted-foreground"> ({x.group_sessions} în grup)</span> : null}
                        </td>
                        <td className="px-3 py-2.5 text-right tabular-nums">
                          {x.cancelled_family + x.cancelled_association} / {x.absent}
                        </td>
                        <td className="px-3 py-2.5 text-right tabular-nums">{x.planned_minutes_done}</td>
                        <td className="px-3 py-2.5 text-right tabular-nums text-primary">{x.real_minutes}</td>
                        <td className="px-3 py-2.5 text-right tabular-nums">{ore(x.activity_minutes ?? 0)}</td>
                        <td className="px-6 py-2.5 text-right tabular-nums text-muted-foreground">
                          {x.target_therapy_minutes != null ? `${ore(x.target_therapy_minutes)} (${x.therapy_hours_per_day} h × ${x.working_days} zile)` : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        )}

        <Card className="mt-6">
          <CardHeader>
            <CardTitle>Detaliile raportului</CardTitle>
            <CardDescription>{raport?.rows.length ?? 0} programări · ora reală și durata planificată se păstrează separat</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            {!raport || raport.rows.length === 0 ? (
              <p className="px-6 pb-6 text-sm text-muted-foreground">{raport ? "Nicio programare pentru filtrele alese." : "Se încarcă…"}</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[900px] text-sm">
                  <thead className="border-y bg-slate-50 text-left text-xs text-muted-foreground">
                    <tr>
                      <th className="px-6 py-2 font-medium">Data</th>
                      <th className="px-3 py-2 font-medium">Copil</th>
                      <th className="px-3 py-2 font-medium">Terapeut</th>
                      <th className="px-3 py-2 font-medium">Tip</th>
                      <th className="px-3 py-2 font-medium">Status</th>
                      <th className="px-3 py-2 text-right font-medium">Planificat</th>
                      <th className="px-6 py-2 text-right font-medium">Real</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {raport.rows.map((r) => (
                      <tr key={r.appointment_id} className={r.needs_review ? "bg-amber-50/50" : ""}>
                        <td className="whitespace-nowrap px-6 py-2.5">
                          {dataScurta(r.date)} <span className="text-muted-foreground">· {interval(r.planned_start, r.planned_end)}</span>
                        </td>
                        <td className="px-3 py-2.5 font-medium">{r.child}</td>
                        <td className="px-3 py-2.5">{r.therapist}</td>
                        <td className="px-3 py-2.5 text-muted-foreground">{r.type}</td>
                        <td className="px-3 py-2.5">
                          <Badge variant="outline" className={`border-transparent ${culoare[r.status] ?? ""}`}>
                            {r.status_label}
                          </Badge>
                          {r.needs_review && <div className="mt-0.5 text-xs text-[#C2560F]">De verificat: {r.review_reasons.join(", ")}</div>}
                          {r.reason && <div className="mt-0.5 text-xs text-muted-foreground">{r.reason}</div>}
                          {r.start_delay_cause && <div className="mt-0.5 text-xs text-muted-foreground">Întârziere {r.start_delay} min: {r.start_delay_cause}</div>}
                        </td>
                        <td className="px-3 py-2.5 text-right tabular-nums">{r.planned_minutes} min</td>
                        <td className="px-6 py-2.5 text-right tabular-nums">
                          {r.done ? (
                            <>
                              <span className={r.real_minutes != null && r.real_minutes < r.planned_minutes * 0.85 ? "font-medium text-[#C2560F]" : ""}>
                                {r.real_minutes} min
                              </span>
                              <div className="text-xs text-muted-foreground">{interval(r.start_real, r.end_real)}</div>
                            </>
                          ) : (
                            "—"
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        {raport && raport.days_off.length > 0 && (
          <Card className="mt-6">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <CalendarOff className="size-5 text-muted-foreground" /> Concedii, medical și zile nelucrătoare
              </CardTitle>
              <CardDescription>Se evidențiază separat în raport și în export.</CardDescription>
            </CardHeader>
            <CardContent className="p-0">
              <ul className="divide-y">
                {raport.days_off.map((z, i) => (
                  <li key={i} className="flex flex-wrap items-center gap-3 px-6 py-2.5 text-sm">
                    <span className="w-44 shrink-0">
                      {dataScurta(z.date)} <span className="text-muted-foreground">({ZILE[z.weekday]})</span>
                    </span>
                    <Badge variant="outline" className="border-transparent bg-slate-100 text-slate-700">
                      {z.type_label}
                    </Badge>
                    <span className="font-medium">{z.therapist ?? "Toată asociația"}</span>
                    {z.note && <span className="text-muted-foreground">{z.note}</span>}
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        )}
      </div>
    </main>
  );
}
