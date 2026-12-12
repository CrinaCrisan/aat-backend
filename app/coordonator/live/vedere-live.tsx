"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { errorMessage, post } from "@/lib/api";
import { useUser } from "@/lib/auth";
import { useServerNow } from "@/lib/clock";
import { useDateReale } from "@/lib/date-reale";
import { cronometru, interval, ora, ziIso } from "@/lib/format";
import type { LiveApi, LiveSedinta, StareCopil, StareTerapeut } from "@/lib/types";

export type FiltruLive = "toate" | "active" | "disponibili";

const stareTerapeut: Record<StareTerapeut, { t: string; cls: string }> = {
  IN_SEDINTA: { t: "În ședință", cls: "bg-primary/10 text-primary" },
  PROGRAMAT_NEINCEPUT: { t: "Programat, nepornit", cls: "bg-amber-50 text-amber-800" },
  LIBER: { t: "Fără ședință activă", cls: "bg-emerald-50 text-emerald-700" },
  INDISPONIBIL: { t: "În afara programului", cls: "bg-slate-100 text-slate-500" },
  CONCEDIU: { t: "Concediu / liber", cls: "bg-slate-100 text-slate-500" },
};

const stareCopil: Record<StareCopil, { t: string; cls: string }> = {
  IN_SEDINTA: { t: "În ședință", cls: "bg-primary/10 text-primary" },
  IN_CENTRU: { t: "În centru, între ședințe", cls: "bg-sky-50 text-sky-800" },
  PREDAT: { t: "Predat părintelui", cls: "bg-slate-100 text-slate-600" },
  NESOSIT: { t: "Nesosit (ora a trecut)", cls: "bg-amber-50 text-amber-800" },
  ASTEPTAT: { t: "Așteptat", cls: "bg-slate-100 text-slate-600" },
};

function Sedinta({ s, acum, onInchide }: { s: LiveSedinta; acum: number | null; onInchide?: () => void }) {
  const scurs = acum !== null ? (acum - Date.parse(s.start_real)) / 1000 : null;
  const plan = s.planned_minutes ?? 60;
  const procent = scurs !== null ? Math.min(100, (scurs / (plan * 60)) * 100) : 0;
  return (
    <div className="mt-3 rounded-lg bg-slate-50 p-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="font-medium">
            {s.child}
            {s.group && <span className="text-muted-foreground"> · {s.group_name ?? "grup"}</span>}
          </div>
          <div className="text-xs text-muted-foreground">
            Programat {interval(s.planned_start, s.planned_end)} · pornită la {ora(s.start_real)}
          </div>
        </div>
        {s.flagged && <Badge className="border-transparent bg-orange-50 text-[#C2560F]">De verificat</Badge>}
      </div>
      <div className="mt-2 text-xl font-semibold tabular-nums text-primary">{scurs !== null ? cronometru(scurs) : "—"}</div>
      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-200">
        <div className="h-full rounded-full bg-primary transition-all" style={{ width: `${procent}%` }} />
      </div>
      {(s.started_other_day || (scurs !== null && scurs > (plan + 30) * 60)) && (
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-amber-800">
          <span>Pare uitată deschisă.</span>
          {onInchide && (
            <Button size="sm" variant="outline" onClick={onInchide}>
              Închide ședința
            </Button>
          )}
        </div>
      )}
    </div>
  );
}

export default function VedereLive({ filtruInitial }: { filtruInitial: FiltruLive }) {
  const { live, reincarca, conectat, token } = useDateReale();
  const coordonator = useUser().user?.role === "coordonator";
  const acum = useServerNow();
  const [filtru, setFiltru] = useState<FiltruLive>(filtruInitial);
  const [vedere, setVedere] = useState<"terapeuti" | "copii">("terapeuti");
  const [deInchis, setDeInchis] = useState<{ s: LiveSedinta; terapeut: string } | null>(null);
  const [oraFinal, setOraFinal] = useState("");
  const [motiv, setMotiv] = useState("");

  const terapeuti = live?.therapists ?? [];
  const inSedinta = terapeuti.filter((t) => t.state === "IN_SEDINTA");
  const fara = terapeuti.filter((t) => t.state !== "IN_SEDINTA");
  const disponibili = terapeuti.filter((t) => t.state === "LIBER");
  const lista = filtru === "active" ? inSedinta : filtru === "disponibili" ? disponibili : terapeuti;

  async function inchide() {
    if (!deInchis || motiv.trim().length < 3) return;
    const zi = ziIso(deInchis.s.start_real);
    try {
      await post(
        `/sessions/${deInchis.s.session_id}/close`,
        { reason: motiv.trim(), end_real: oraFinal ? `${zi}T${oraFinal}:00` : null },
        token
      );
      toast.success("Ședința a fost închisă. Rămâne în istoric, cu motivul.");
      setDeInchis(null);
    } catch (e) {
      toast.error(errorMessage(e));
    }
    reincarca();
  }

  const taburi: { cheie: FiltruLive; eticheta: string; numar: number }[] = [
    { cheie: "toate", eticheta: "Toți", numar: terapeuti.length },
    { cheie: "active", eticheta: "În ședință", numar: inSedinta.length },
    { cheie: "disponibili", eticheta: "Fără ședință, în program", numar: disponibili.length },
  ];

  const cardTerapeut = (t: LiveApi["therapists"][number]) => {
    const st = stareTerapeut[t.state];
    return (
      <div key={t.id} className="rounded-xl border border-slate-200 bg-white p-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="font-semibold">{t.name}</div>
            <div className="text-xs text-muted-foreground">
              {t.day_off ? t.day_off : `Program azi: ${t.hours_today ?? "fără limite"}`} · {t.appointments_today} programări azi
            </div>
          </div>
          <Badge variant="outline" className={`border-transparent ${st.cls}`}>
            {st.t}
          </Badge>
        </div>
        {t.sessions.map((s) => (
          <Sedinta
            key={s.session_id}
            s={s}
            acum={acum}
            onInchide={coordonator ? () => { setDeInchis({ s, terapeut: t.name }); setOraFinal(""); setMotiv(""); } : undefined}
          />
        ))}
        {t.planned_now.map((p) => (
          <div key={p.appointment_id} className="mt-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
            Programat acum cu <b>{p.child}</b> ({interval(p.start, p.end)}), dar ședința nu a pornit.
          </div>
        ))}
        <div className="mt-2 text-sm text-muted-foreground">
          {t.next ? `Următoarea: ${t.next.child}, ${interval(t.next.start, t.next.end)}` : "Nicio programare rămasă azi"}
        </div>
      </div>
    );
  };

  return (
    <main className="min-h-screen bg-slate-50 p-6 md:p-10">
      <div className="mx-auto max-w-[1240px]">
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-semibold">Monitorizare live</h1>
          <span
            className={`flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${
              conectat ? "bg-primary/10 text-primary" : "bg-slate-100 text-slate-500"
            }`}
          >
            <span className={`size-2 rounded-full ${conectat ? "animate-pulse bg-primary" : "bg-slate-400"}`} />
            {conectat ? "Live" : "Se reconectează…"}
          </span>
          <span className="text-sm text-muted-foreground">Ora: {acum ? ora(new Date(acum)) : "–"}</span>
        </div>
        <p className="mt-1 text-sm text-muted-foreground">
          Disponibilitatea pentru o programare nouă se verifică și în orar (Programări / Planificare).
        </p>

        <div className="mt-6 flex flex-wrap gap-2">
          <div className="flex rounded-full border bg-white p-0.5">
            {(["terapeuti", "copii"] as const).map((v) => (
              <button
                key={v}
                onClick={() => setVedere(v)}
                className={`rounded-full px-4 py-1.5 text-sm font-medium ${vedere === v ? "bg-navy text-white" : "text-slate-700"}`}
              >
                {v === "terapeuti" ? "Terapeuți" : `Copii (${live?.children.length ?? 0})`}
              </button>
            ))}
          </div>
          {vedere === "terapeuti" &&
            taburi.map((t) => {
              const activ = filtru === t.cheie;
              return (
                <button
                  key={t.cheie}
                  onClick={() => setFiltru(t.cheie)}
                  className={`rounded-full border px-3 py-1.5 text-sm font-medium transition ${
                    activ ? "border-primary bg-primary text-primary-foreground" : "border-slate-200 bg-white text-slate-700 hover:border-primary/40"
                  }`}
                >
                  {t.eticheta} <span className={activ ? "opacity-80" : "text-muted-foreground"}>{t.numar}</span>
                </button>
              );
            })}
        </div>

        {vedere === "terapeuti" && (
          <>
            {filtru === "toate" ? (
              <>
                <Card className="mt-4">
                  <CardHeader>
                    <CardTitle>În ședință acum</CardTitle>
                    <CardDescription>{inSedinta.length} terapeuți</CardDescription>
                  </CardHeader>
                  <CardContent>
                    {inSedinta.length === 0 ? (
                      <p className="text-sm text-muted-foreground">Nicio ședință activă în acest moment.</p>
                    ) : (
                      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{inSedinta.map(cardTerapeut)}</div>
                    )}
                  </CardContent>
                </Card>
                <Card className="mt-4">
                  <CardHeader>
                    <CardTitle>Fără ședință activă</CardTitle>
                    <CardDescription>Starea e corelată cu orarul (programare acum, program de lucru, concediu).</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{fara.map(cardTerapeut)}</div>
                  </CardContent>
                </Card>
              </>
            ) : (
              <div className="mt-4 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                {lista.length === 0 ? <p className="text-sm text-muted-foreground">Niciun terapeut în această categorie.</p> : lista.map(cardTerapeut)}
              </div>
            )}
          </>
        )}

        {vedere === "copii" && (
          <Card className="mt-4">
            <CardHeader>
              <CardTitle>Copiii cu program azi</CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[720px] text-sm">
                  <thead className="border-y bg-slate-50 text-left text-xs text-muted-foreground">
                    <tr>
                      <th className="px-6 py-2 font-medium">Copil</th>
                      <th className="px-3 py-2 font-medium">Stare</th>
                      <th className="px-3 py-2 font-medium">Cu cine</th>
                      <th className="px-3 py-2 font-medium">Sosit</th>
                      <th className="px-3 py-2 font-medium">Predat</th>
                      <th className="px-6 py-2 font-medium">Următoarea ședință</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {(live?.children ?? []).map((c) => (
                      <tr key={c.id}>
                        <td className="px-6 py-2.5 font-medium">{c.name}</td>
                        <td className="px-3 py-2.5">
                          <Badge variant="outline" className={`border-transparent ${stareCopil[c.state].cls}`}>
                            {stareCopil[c.state].t}
                          </Badge>
                        </td>
                        <td className="px-3 py-2.5">
                          {c.therapist ? `${c.therapist} · ${acum && c.session_start ? cronometru((acum - Date.parse(c.session_start)) / 1000) : ""}` : "–"}
                        </td>
                        <td className="px-3 py-2.5">{ora(c.arrived_at)}</td>
                        <td className="px-3 py-2.5">{ora(c.handed_over_at)}</td>
                        <td className="px-6 py-2.5">{c.next ? `${ora(c.next.start)} cu ${c.next.therapist}` : "–"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        )}
      </div>

      <Dialog open={deInchis !== null} onOpenChange={(o) => !o && setDeInchis(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Închide ședința uitată</DialogTitle>
            <DialogDescription>
              {deInchis?.s.child} · {deInchis?.terapeut} · pornită la {ora(deInchis?.s.start_real)}. Închiderea rămâne în istoric, cu
              motivul tău.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1.5">
              <label htmlFor="ora-final" className="text-sm font-medium">
                Ora reală de final (gol = acum)
              </label>
              <Input id="ora-final" type="time" value={oraFinal} onChange={(e) => setOraFinal(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="motiv-inchidere" className="text-sm font-medium">
                Motiv <span className="text-rose-600">*</span>
              </label>
              <Textarea
                id="motiv-inchidere"
                placeholder="Ex: terapeutul a uitat să oprească; confirmat telefonic că s-a terminat la 16:00"
                value={motiv}
                onChange={(e) => setMotiv(e.target.value)}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeInchis(null)}>
              Renunță
            </Button>
            <Button onClick={inchide} disabled={motiv.trim().length < 3}>
              Închide ședința
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </main>
  );
}
