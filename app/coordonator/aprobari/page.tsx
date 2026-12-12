"use client";

import { useCallback, useEffect, useState } from "react";
import { Check, Pencil, TriangleAlert, X } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api, errorMessage, post } from "@/lib/api";
import { useDateReale } from "@/lib/date-reale";
import { dataScurta, interval, ora, oraIso, ziIso } from "@/lib/format";
import type { ExceptieApi } from "@/lib/types";

type Actiune = { e: ExceptieApi; tip: "corectie" | "respingere" };

function Ore({ e }: { e: ExceptieApi }) {
  const corectat = e.start_real_recorded || e.end_real_recorded;
  return (
    <div className="mt-1 text-sm">
      {e.planned_start && (
        <span className="text-muted-foreground">Programat {interval(e.planned_start, e.planned_end)} · </span>
      )}
      Înregistrat:{" "}
      <span className={corectat ? "text-muted-foreground line-through" : "font-medium"}>
        {ora(e.start_real_recorded ?? e.start_real)} → {e.end_real || e.end_real_recorded ? ora(e.end_real_recorded ?? e.end_real) : "în curs"}
      </span>
      {corectat && (
        <>
          {" "}
          <span className="font-medium">
            corectat {ora(e.start_real)} → {ora(e.end_real)}
          </span>
        </>
      )}
      {e.real_minutes != null && <span className="text-muted-foreground"> · {e.real_minutes} min reale</span>}
    </div>
  );
}

export default function Aprobari() {
  const { exceptii, token, reincarca } = useDateReale();
  const [istoric, setIstoric] = useState<ExceptieApi[]>([]);
  const [actiune, setActiune] = useState<Actiune | null>(null);
  const [start, setStart] = useState("");
  const [stop, setStop] = useState("");
  const [motiv, setMotiv] = useState("");

  const incarcaIstoric = useCallback(async () => {
    if (!token) return;
    try {
      setIstoric(await api<ExceptieApi[]>("/exceptions?status=REZOLVATE&limit=100", {}, token));
    } catch {
      // reîncercăm la următoarea acțiune
    }
  }, [token]);

  useEffect(() => {
    const t = setTimeout(incarcaIstoric, 0);
    return () => clearTimeout(t);
  }, [incarcaIstoric, exceptii.length]);

  async function trimite(e: ExceptieApi, ruta: "approve" | "reject", corp: object, mesaj: string) {
    try {
      await post(`/exceptions/${e.id}/${ruta}`, corp, token);
      toast.success(mesaj);
      setActiune(null);
    } catch (err) {
      toast.error(errorMessage(err));
    }
    await Promise.all([reincarca(), incarcaIstoric()]);
  }

  function deschide(e: ExceptieApi, tip: Actiune["tip"]) {
    setActiune({ e, tip });
    setStart(e.start_real ? oraIso(e.start_real) : "");
    setStop(e.end_real ? oraIso(e.end_real) : "");
    setMotiv("");
  }

  function salveaza() {
    if (!actiune || !motiv.trim()) return;
    const { e, tip } = actiune;
    if (tip === "respingere") {
      trimite(e, "reject", { note: motiv.trim() }, "Respinsă: ședința nu se mai numără ca efectuată.");
      return;
    }
    const zi = ziIso(e.start_real ?? new Date());
    const corp: Record<string, string> = { note: motiv.trim() };
    if (start && e.start_real && start !== oraIso(e.start_real)) corp.start_real = `${zi}T${start}:00`;
    if (stop && (!e.end_real || stop !== oraIso(e.end_real))) corp.end_real = `${zi}T${stop}:00`;
    trimite(e, "approve", corp, "Aprobată cu corecție. Ora înregistrată inițial rămâne în istoric.");
  }

  const activa = (e: ExceptieApi) => e.session_status === "ACTIVA";

  return (
    <main className="min-h-screen bg-slate-50 p-6 md:p-10">
      <div className="mx-auto max-w-[1240px]">
        <h1 className="mt-2 text-2xl font-semibold">Aprobări</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Preluări cu ședința anterioară uitată deschisă, start/stop rapid și porniri în afara orarului. Corecțiile cer motiv și
          păstrează ora înregistrată.
        </p>

        <Card className="mt-6">
          <CardHeader>
            <CardTitle>Coada de aprobare</CardTitle>
            <CardDescription>{exceptii.length} în așteptare</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            {exceptii.length === 0 ? (
              <p className="px-6 pb-6 text-sm text-muted-foreground">Nicio excepție de verificat. Totul e în regulă.</p>
            ) : (
              <ul className="divide-y">
                {exceptii.map((e) => (
                  <li key={e.id} className="flex flex-col gap-3 px-6 py-4 lg:flex-row lg:items-center">
                    <div className="flex size-10 shrink-0 items-center justify-center rounded-full bg-[#F8871C]/15 text-[#C2560F]">
                      <TriangleAlert className="size-5" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium">
                          {e.child} · {e.therapist}
                        </span>
                        <Badge variant="outline" className="border-transparent bg-[#F8871C]/15 text-[#C2560F]">
                          {e.type_label}
                        </Badge>
                        <span className="text-xs text-muted-foreground">{e.start_real ? dataScurta(e.start_real) : ""}</span>
                      </div>
                      <div className="text-sm text-muted-foreground">{e.reason}</div>
                      {e.type === "PRELUARE_CONFIRMATA" && (
                        <div className="text-sm text-muted-foreground">
                          Preluat de <b>{e.taken_over_by}</b> la {ora(e.taken_over_at)} (motivul terapeutului de mai sus). Ședința lui{" "}
                          {e.therapist} a fost închisă automat la ora preluării.
                        </div>
                      )}
                      <Ore e={e} />
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Button variant="outline" disabled={activa(e)} onClick={() => deschide(e, "corectie")}>
                        <Pencil className="size-4" /> Corectează
                      </Button>
                      <Button variant="outline" disabled={activa(e)} onClick={() => deschide(e, "respingere")}>
                        <X className="size-4" /> Respinge
                      </Button>
                      <Button onClick={() => trimite(e, "approve", {}, "Aprobată.")}>
                        <Check className="size-4" /> Aprobă
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card className="mt-6">
          <CardHeader>
            <CardTitle>Istoric</CardTitle>
            <CardDescription>Ultimele cazuri rezolvate, cu orele înregistrate și corecțiile.</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            {istoric.length === 0 ? (
              <p className="px-6 pb-6 text-sm text-muted-foreground">Niciun caz rezolvat încă.</p>
            ) : (
              <ul className="divide-y">
                {istoric.map((e) => (
                  <li key={e.id} className="px-6 py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium">
                        {e.child} · {e.therapist}
                      </span>
                      <Badge variant="outline" className="border-transparent bg-slate-100 text-slate-700">
                        {e.type_label}
                      </Badge>
                      {e.status === "APROBAT" ? (
                        <Badge variant="outline" className="border-transparent bg-emerald-50 text-emerald-700">
                          Aprobată
                        </Badge>
                      ) : (
                        <Badge variant="outline" className="border-transparent bg-red-50 text-red-700">
                          Respinsă
                        </Badge>
                      )}
                      <span className="text-xs text-muted-foreground">
                        {e.resolved_by} · {e.resolved_at ? `${dataScurta(e.resolved_at)} ${ora(e.resolved_at)}` : ""}
                      </span>
                    </div>
                    <div className="text-sm text-muted-foreground">{e.reason}</div>
                    <Ore e={e} />
                    {e.resolution_note && <div className="text-sm text-muted-foreground">Notă coordonator: „{e.resolution_note}”</div>}
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      <Dialog open={actiune !== null} onOpenChange={(o) => !o && setActiune(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{actiune?.tip === "respingere" ? "Respinge cazul" : "Corectează orele și aprobă"}</DialogTitle>
            <DialogDescription>
              {actiune?.e.child} · {actiune?.e.therapist}.{" "}
              {actiune?.tip === "respingere"
                ? "Ședința respinsă nu se numără în raport; programarea redevine planificată."
                : "Ora înregistrată inițial rămâne vizibilă în istoric și în export."}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            {actiune && <Ore e={actiune.e} />}
            {actiune?.tip === "corectie" && (
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <label htmlFor="start" className="text-sm font-medium">
                    Start corect
                  </label>
                  <Input id="start" type="time" value={start} onChange={(ev) => setStart(ev.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <label htmlFor="stop" className="text-sm font-medium">
                    Stop corect
                  </label>
                  <Input id="stop" type="time" value={stop} onChange={(ev) => setStop(ev.target.value)} />
                </div>
              </div>
            )}
            <div className="space-y-1.5">
              <label htmlFor="motiv" className="text-sm font-medium">
                Motiv <span className="text-rose-600">*</span>
              </label>
              <Textarea
                id="motiv"
                placeholder={
                  actiune?.tip === "respingere" ? "Ex: start apăsat din greșeală, copilul nu era prezent" : "Ex: confirmat cu terapeutul că s-a încheiat la 10:00"
                }
                value={motiv}
                onChange={(ev) => setMotiv(ev.target.value)}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setActiune(null)}>
              Renunță
            </Button>
            <Button onClick={salveaza} disabled={!motiv.trim()}>
              {actiune?.tip === "respingere" ? "Respinge" : "Salvează și aprobă"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </main>
  );
}
