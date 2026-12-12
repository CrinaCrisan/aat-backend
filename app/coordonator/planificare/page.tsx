"use client";

import { useCallback, useEffect, useState } from "react";
import { ArrowRight, CalendarX2, Wand2 } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PageHero } from "@/components/aat/page-hero";
import { api, errorMessage, post } from "@/lib/api";
import { useUser } from "@/lib/auth";
import { dataLunga, dataScurta, interval, mutaZi, ziIso } from "@/lib/format";
import type { MutarePlan, TerapeutApi } from "@/lib/types";

type Rezultat = { dry_run: boolean; moved: MutarePlan[]; unplaced: MutarePlan[]; already_ok?: MutarePlan[] };

const selectClass =
  "h-9 w-full rounded-md border border-input bg-white px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50";

function Tabel({ r }: { r: Rezultat }) {
  return (
    <div className="space-y-4">
      {r.moved.length > 0 && (
        <div>
          <p className="mb-2 text-sm font-semibold">{r.dry_run ? "Se pot muta" : "Mutate"} ({r.moved.length})</p>
          <ul className="divide-y rounded-lg border">
            {r.moved.map((m) => (
              <li key={m.appointment_ids.join("-")} className="flex flex-wrap items-center gap-2 px-4 py-2.5 text-sm">
                <b className="min-w-24">{m.children.join(" + ")}</b>
                <span className="text-muted-foreground">
                  {dataScurta(m.date)} · {interval(m.start, m.end)} · {m.from_therapist}
                </span>
                <ArrowRight className="size-4 text-primary" />
                <span className="font-medium">
                  {m.to_therapist} · {interval(m.new_start, m.new_end)}
                </span>
                {m.same_time ? (
                  <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs text-emerald-700">aceeași oră</span>
                ) : (
                  <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs text-amber-800">altă oră – anunță familia</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
      {r.unplaced.length > 0 && (
        <div>
          <p className="mb-2 text-sm font-semibold text-rose-700">Nu încap ({r.unplaced.length}) – rămân vizibile aici și în Programări</p>
          <ul className="divide-y rounded-lg border border-rose-200 bg-rose-50/40">
            {r.unplaced.map((m) => (
              <li key={m.appointment_ids.join("-")} className="px-4 py-2.5 text-sm">
                <b>{m.children.join(" + ")}</b>{" "}
                <span className="text-muted-foreground">
                  {dataScurta(m.date)} · {interval(m.start, m.end)} · {m.from_therapist}
                </span>
                <div className="text-rose-800">{m.reasons?.join(" ")}</div>
              </li>
            ))}
          </ul>
        </div>
      )}
      {r.moved.length === 0 && r.unplaced.length === 0 && <p className="text-sm text-muted-foreground">Nimic de mutat.</p>}
    </div>
  );
}

export default function Planificare() {
  const token = useUser().user?.token;
  const [azi] = useState(() => ziIso());
  const [terapeuti, setTerapeuti] = useState<TerapeutApi[]>([]);
  const [terapeut, setTerapeut] = useState<number | "">("");
  const [zi, setZi] = useState(azi);
  const [motiv, setMotiv] = useState("");
  const [rez, setRez] = useState<Rezultat | null>(null);
  const [de, setDe] = useState(azi);
  const [panaLa, setPanaLa] = useState(mutaZi(azi, 13));
  const [probleme, setProbleme] = useState<MutarePlan[]>([]);
  const [replan, setReplan] = useState<Rezultat | null>(null);
  const [lucrez, setLucrez] = useState(false);

  const incarcaProbleme = useCallback(async () => {
    if (!token) return;
    try {
      setProbleme(await api<MutarePlan[]>(`/planner/problems?date_from=${de}&date_to=${panaLa}`, {}, token));
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }, [token, de, panaLa]);

  useEffect(() => {
    const t = setTimeout(incarcaProbleme, 0);
    return () => clearTimeout(t);
  }, [incarcaProbleme]);

  useEffect(() => {
    if (!token) return;
    api<TerapeutApi[]>("/therapists", {}, token)
      .then((t) => setTerapeuti(t.filter((x) => x.is_active)))
      .catch(() => {});
  }, [token]);

  async function redistribuie(dryRun: boolean) {
    if (!terapeut) return;
    setLucrez(true);
    try {
      const r = await post<Rezultat>(
        "/planner/redistribute",
        { therapist_id: terapeut, date: zi, dry_run: dryRun, mark_absent: true, reason: motiv.trim() || null },
        token
      );
      setRez(r);
      if (!dryRun) {
        toast.success(`${r.moved.length} ședințe mutate${r.unplaced.length ? `, ${r.unplaced.length} nu au încăput` : ""}. Absența a fost înregistrată.`);
        incarcaProbleme();
      }
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setLucrez(false);
    }
  }

  async function replanifica(dryRun: boolean) {
    setLucrez(true);
    try {
      const r = await post<Rezultat>(
        "/planner/replan",
        { appointment_ids: probleme.flatMap((p) => p.appointment_ids), dry_run: dryRun },
        token
      );
      setReplan(r);
      if (!dryRun) {
        toast.success(`${r.moved.length} programări mutate.`);
        incarcaProbleme();
      }
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setLucrez(false);
    }
  }

  const numeTerapeut = terapeuti.find((t) => t.id === terapeut)?.full_name;

  return (
    <>
      <PageHero
        eticheta="PLANIFICARE"
        titlu={
          <>
            Absențe și <span className="text-brand-orange">redistribuire</span>
          </>
        }
        subtitlu="Ședințele se mută doar la terapeuți compatibili, în intervale libere și neblocate. Ce nu încape rămâne vizibil."
      />
      <main className="mx-auto -mt-20 max-w-[1240px] space-y-6 px-6 pb-14 md:px-10">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <CalendarX2 className="size-5" /> Un terapeut lipsește
            </CardTitle>
            <CardDescription>Ex.: L. lipsește miercuri. Absența se înregistrează ca zi liberă și apare separat în rapoarte.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 md:grid-cols-4">
              <div className="space-y-1.5">
                <span className="text-sm font-medium">Terapeut</span>
                <select className={selectClass} value={terapeut} onChange={(e) => { setTerapeut(e.target.value ? Number(e.target.value) : ""); setRez(null); }}>
                  <option value="">Alege</option>
                  {terapeuti.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.full_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1.5">
                <span className="text-sm font-medium">Ziua</span>
                <Input type="date" value={zi} onChange={(e) => { setZi(e.target.value); setRez(null); }} />
              </div>
              <div className="space-y-1.5 md:col-span-2">
                <span className="text-sm font-medium">Motiv (opțional)</span>
                <Input value={motiv} placeholder="Ex: concediu medical" onChange={(e) => setMotiv(e.target.value)} />
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" disabled={!terapeut || lucrez} onClick={() => redistribuie(true)}>
                Previzualizează
              </Button>
              <Button disabled={!rez || !rez.dry_run || lucrez || rez.moved.length + rez.unplaced.length === 0} onClick={() => redistribuie(false)}>
                Aplică: {numeTerapeut ?? "terapeutul"} lipsește {zi ? dataLunga(zi) : ""}
              </Button>
            </div>
            {rez && <Tabel r={rez} />}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Wand2 className="size-5" /> Probleme în orar
            </CardTitle>
            <CardDescription>
              Programări care încalcă regulile: concediu, interval blocat, în afara programului, disponibilitatea copilului (ex. A.S. doar
              după 14:00), relație copil–terapeut.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap items-end gap-3">
              <div className="space-y-1.5">
                <span className="text-sm font-medium">De la</span>
                <Input type="date" value={de} onChange={(e) => setDe(e.target.value)} />
              </div>
              <div className="space-y-1.5">
                <span className="text-sm font-medium">Până la</span>
                <Input type="date" value={panaLa} onChange={(e) => setPanaLa(e.target.value)} />
              </div>
              <Button variant="outline" onClick={incarcaProbleme}>
                Reverifică
              </Button>
            </div>
            {probleme.length === 0 ? (
              <p className="text-sm text-emerald-700">Nicio problemă în intervalul ales.</p>
            ) : (
              <>
                <ul className="divide-y rounded-lg border">
                  {probleme.map((p) => (
                    <li key={p.appointment_ids.join("-")} className="px-4 py-2.5 text-sm">
                      <b>{p.children.join(" + ")}</b>{" "}
                      <span className="text-muted-foreground">
                        {dataScurta(p.date)} · {interval(p.start, p.end)} · {p.from_therapist}
                      </span>
                      <div className="text-rose-800">{p.reasons?.join(" ")}</div>
                    </li>
                  ))}
                </ul>
                <div className="flex flex-wrap gap-2">
                  <Button variant="outline" disabled={lucrez} onClick={() => replanifica(true)}>
                    Propune mutări
                  </Button>
                  <Button disabled={!replan?.dry_run || lucrez || replan.moved.length === 0} onClick={() => replanifica(false)}>
                    Aplică mutările propuse
                  </Button>
                </div>
              </>
            )}
            {replan && <Tabel r={replan} />}
          </CardContent>
        </Card>
      </main>
    </>
  );
}
