"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Ban, ChevronLeft, ChevronRight, Clock4, FileSpreadsheet, Pencil, Plus, TriangleAlert, UserX } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { PageHero } from "@/components/aat/page-hero";
import ImportOrar from "@/components/coordonator/import-orar";
import { ApiError, api, errorMessage, patch, post } from "@/lib/api";
import { useUser } from "@/lib/auth";
import { dataLunga, interval, laData, mutaZi, oraIso, ziIso } from "@/lib/format";
import { chipStatus, etichetaStatus, motivAnulare, statusProgramare, type StatusProgramare } from "@/lib/status";
import type { CopilApi, MutarePlan, OrarApi, ProgramareApi, TerapeutApi } from "@/lib/types";

type Filtru = "toate" | StatusProgramare;
type Dialoguri =
  | { tip: "adauga" }
  | { tip: "modifica"; p: ProgramareApi }
  | { tip: "anulare"; p: ProgramareApi }
  | { tip: "absent"; p: ProgramareApi }
  | { tip: "plecare"; p: ProgramareApi }
  | null;

const filtre: { cheie: Filtru; eticheta: string }[] = [
  { cheie: "toate", eticheta: "Toate" },
  { cheie: "programata", eticheta: "Programate" },
  { cheie: "activa", eticheta: "Active" },
  { cheie: "finalizata", eticheta: "Finalizate" },
  { cheie: "de_verificat", eticheta: "De verificat" },
  { cheie: "anulata", eticheta: "Anulate" },
  { cheie: "absent", eticheta: "Absențe" },
];

const selectClass =
  "h-10 w-full rounded-[10px] border border-[#D5DCE5] bg-white px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50";

function Probleme({ lista }: { lista: string[] }) {
  if (!lista.length) return null;
  return (
    <ul className="space-y-1 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">
      {lista.map((p) => (
        <li key={p}>• {p}</li>
      ))}
    </ul>
  );
}

export default function ProgramariClient({ dataInitiala, adaugaInitial }: { dataInitiala?: string; adaugaInitial?: boolean }) {
  const token = useUser().user?.token;
  const [azi] = useState(() => ziIso());
  const [zi, setZi] = useState(dataInitiala ?? azi);
  const [lista, setLista] = useState<ProgramareApi[]>([]);
  const [probleme, setProbleme] = useState<MutarePlan[]>([]);
  const [copii, setCopii] = useState<CopilApi[]>([]);
  const [terapeuti, setTerapeuti] = useState<TerapeutApi[]>([]);
  const [filtru, setFiltru] = useState<Filtru>("toate");
  const [dialog, setDialog] = useState<Dialoguri>(adaugaInitial ? { tip: "adauga" } : null);
  const [importDeschis, setImportDeschis] = useState(false);

  // câmpurile formularelor
  const [copiiAlesi, setCopiiAlesi] = useState<number[]>([]);
  const [terapeut, setTerapeut] = useState<number | "">("");
  const [data, setData] = useState(zi);
  const [ora1, setOra1] = useState("09:00");
  const [ora2, setOra2] = useState("10:00");
  const [motiv, setMotiv] = useState("");
  const [cine, setCine] = useState<"familie" | "asociatie">("familie");
  const [totGrupul, setTotGrupul] = useState(true);
  const [erori, setErori] = useState<string[]>([]);
  const [trimit, setTrimit] = useState(false);

  const incarca = useCallback(async () => {
    if (!token) return;
    try {
      const [s, pr] = await Promise.all([
        api<OrarApi>(`/schedule?day=${zi}`, {}, token),
        api<MutarePlan[]>(`/planner/problems?date_from=${zi}&date_to=${zi}`, {}, token),
      ]);
      setLista(s.items);
      setProbleme(pr);
    } catch (e) {
      toast.error(errorMessage(e), { id: "programari" });
    }
  }, [token, zi]);

  useEffect(() => {
    const prima = setTimeout(incarca, 0);
    const id = setInterval(incarca, 15000);
    return () => {
      clearTimeout(prima);
      clearInterval(id);
    };
  }, [incarca]);

  useEffect(() => {
    if (!token) return;
    Promise.all([api<CopilApi[]>("/children", {}, token), api<TerapeutApi[]>("/therapists", {}, token)])
      .then(([c, t]) => {
        setCopii(c.filter((x) => x.is_active));
        setTerapeuti(t.filter((x) => x.is_active));
      })
      .catch(() => {});
  }, [token]);

  const eAzi = zi === azi;
  const statusuri = lista.map((p) => ({ p, st: statusProgramare(p) }));
  const numar = (f: Filtru) => (f === "toate" ? lista.length : statusuri.filter((x) => x.st === f).length);
  const vizibile = filtru === "toate" ? statusuri : statusuri.filter((x) => x.st === filtru);

  function deschide(d: NonNullable<Dialoguri>) {
    setErori([]);
    setTrimit(false);
    if (d.tip === "adauga") {
      setCopiiAlesi([]);
      setTerapeut("");
      setData(zi);
      setOra1("09:00");
      setOra2("10:00");
      setMotiv("");
    } else {
      const p = d.p;
      setTerapeut(p.therapist_id);
      setData(ziIso(p.start_planned));
      setOra1(oraIso(p.start_planned));
      setOra2(d.tip === "plecare" ? oraIso(new Date()) : oraIso(p.end_planned));
      setMotiv(d.tip === "anulare" ? "Anulat de familie" : "");
      setCine("familie");
      setTotGrupul(true);
    }
    setDialog(d);
  }

  async function executa(fn: () => Promise<unknown>, mesaj: string) {
    setTrimit(true);
    setErori([]);
    try {
      await fn();
      toast.success(mesaj);
      setDialog(null);
      await incarca();
    } catch (e) {
      setErori(e instanceof ApiError && e.problems.length ? e.problems : [errorMessage(e)]);
    } finally {
      setTrimit(false);
    }
  }

  function confirma() {
    if (!dialog) return;
    if (dialog.tip === "adauga") {
      return executa(
        () =>
          post(
            "/appointments",
            {
              child_ids: copiiAlesi,
              therapist_id: terapeut,
              start_planned: laData(data, ora1),
              end_planned: laData(data, ora2),
              reason: motiv.trim() || null,
            },
            token
          ),
        copiiAlesi.length > 1 ? "Ședința de grup a fost programată." : "Programarea a fost adăugată."
      );
    }
    const p = dialog.p;
    if (dialog.tip === "modifica") {
      return executa(
        () =>
          patch(
            `/appointments/${p.id}`,
            {
              therapist_id: terapeut || null,
              start_planned: laData(data, ora1),
              end_planned: laData(data, ora2),
              reason: motiv.trim(),
              whole_group: totGrupul,
            },
            token
          ),
        "Programarea a fost modificată. Programarea inițială rămâne în istoric."
      );
    }
    if (dialog.tip === "anulare")
      return executa(() => post(`/appointments/${p.id}/cancel`, { reason: motiv.trim(), by: cine }, token), "Programarea a fost anulată.");
    if (dialog.tip === "absent")
      return executa(() => post(`/appointments/${p.id}/absent`, { reason: motiv.trim() }, token), "Absența a fost marcată.");
    if (dialog.tip === "plecare")
      return executa(
        () => post("/appointments/early-leave", { child_id: p.child_id, leave_at: laData(data, ora2), reason: motiv.trim() }, token),
        "Programul copilului a fost ajustat."
      );
  }

  const motivObligatoriu = dialog?.tip !== "adauga";
  const poateConfirma =
    !trimit &&
    (!motivObligatoriu || motiv.trim().length >= 3) &&
    (dialog?.tip !== "adauga" || (copiiAlesi.length > 0 && terapeut !== "" && ora1 < ora2)) &&
    (dialog?.tip !== "modifica" || ora1 < ora2);

  const titluDialog: Record<NonNullable<Dialoguri>["tip"], string> = {
    adauga: "Programare nouă",
    modifica: "Modifică programarea",
    anulare: "Anulează programarea",
    absent: "Marchează absența",
    plecare: "Copilul pleacă mai devreme",
  };

  return (
    <>
      <PageHero
        eticheta={eAzi ? "PROGRAMĂRI · AZI" : "PROGRAMĂRI"}
        titlu={
          eAzi ? (
            <>
              Orarul <span className="text-brand-orange">de azi</span>
            </>
          ) : (
            <>
              Orarul pentru <span className="text-brand-orange">{dataLunga(zi)}</span>
            </>
          )
        }
        subtitlu="Încarcă orarul din Excel, adaugă sau mută programări, marchează anulări și absențe. Istoricul se păstrează."
      />

      <main className="mx-auto -mt-20 max-w-[1240px] px-6 pb-14 md:px-10">
        <section className="rounded-2xl border-t-[6px] border-brand-orange bg-white px-7 py-6 shadow-[0_16px_40px_rgba(18,26,46,0.12)]">
          <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
            <div className="flex flex-col gap-2">
              <span className="text-xs font-bold tracking-[0.12em] text-slate-600">ZIUA</span>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  aria-label="Ziua anterioară"
                  onClick={() => setZi(mutaZi(zi, -1))}
                  className="flex size-10 items-center justify-center rounded-[10px] border border-[#D5DCE5] transition hover:border-primary hover:bg-sky-50"
                >
                  <ChevronLeft className="size-5" />
                </button>
                <input
                  type="date"
                  aria-label="Alege ziua"
                  value={zi}
                  onChange={(e) => e.target.value && setZi(e.target.value)}
                  className="h-10 rounded-[10px] border border-[#D5DCE5] px-3 text-sm font-medium outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
                />
                <button
                  type="button"
                  aria-label="Ziua următoare"
                  onClick={() => setZi(mutaZi(zi, 1))}
                  className="flex size-10 items-center justify-center rounded-[10px] border border-[#D5DCE5] transition hover:border-primary hover:bg-sky-50"
                >
                  <ChevronRight className="size-5" />
                </button>
                <button
                  type="button"
                  onClick={() => setZi(azi)}
                  disabled={eAzi}
                  className="h-10 rounded-[10px] px-3 text-sm font-semibold text-primary transition hover:bg-sky-50 disabled:text-slate-400 disabled:hover:bg-transparent"
                >
                  Azi
                </button>
              </div>
            </div>
            <div className="flex flex-wrap gap-2.5">
              <button
                type="button"
                onClick={() => setImportDeschis(true)}
                className="flex h-12 items-center gap-2 rounded-[10px] border border-[#D5DCE5] bg-white px-[18px] text-sm font-bold uppercase tracking-[0.06em] transition hover:border-primary hover:bg-sky-50"
              >
                <FileSpreadsheet className="size-[18px]" /> Încarcă orar
              </button>
              <button
                type="button"
                onClick={() => deschide({ tip: "adauga" })}
                className="flex h-12 items-center gap-2 rounded-[10px] bg-primary px-[18px] text-sm font-bold uppercase tracking-[0.06em] text-white transition hover:bg-[#22679F]"
              >
                <Plus className="size-[18px]" /> Adaugă programare
              </button>
            </div>
          </div>

          <div className="mt-5 flex flex-col gap-2">
            <span className="text-xs font-bold tracking-[0.12em] text-slate-600">STATUS</span>
            <div role="group" aria-label="Filtru după status" className="flex w-fit flex-wrap gap-0.5 rounded-xl bg-[#EEF1F5] p-1">
              {filtre.map((f) => {
                const activ = filtru === f.cheie;
                return (
                  <button
                    key={f.cheie}
                    type="button"
                    aria-pressed={activ}
                    onClick={() => setFiltru(f.cheie)}
                    className={`h-10 rounded-[9px] px-4 text-sm transition ${
                      activ ? "bg-primary font-bold text-white" : "font-semibold text-slate-600 hover:bg-[#E1E7EF] hover:text-navy"
                    }`}
                  >
                    {f.eticheta} <span className={activ ? "opacity-75" : "text-slate-400"}>{numar(f.cheie)}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </section>

        {probleme.length > 0 && (
          <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-amber-200 bg-amber-50 px-5 py-3 text-sm text-amber-900">
            <TriangleAlert className="size-4" />
            {probleme.length} programări din această zi încalcă regulile de orar (concediu, blocaj, disponibilitate).
            <Link href="/coordonator/planificare" className="font-bold underline">
              Rezolvă în Planificare →
            </Link>
          </div>
        )}

        <section className="mt-6 overflow-hidden rounded-2xl border border-[#E3E8EF] bg-white">
          {vizibile.length === 0 ? (
            <p className="px-6 py-12 text-center text-slate-500">
              Nicio programare {filtru === "toate" ? "în această zi" : "pentru acest filtru"}.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1100px] text-[15px]">
                <thead>
                  <tr className="border-b border-[#E3E8EF] bg-[#F7F9FB] text-left text-xs font-bold tracking-[0.12em] text-slate-500">
                    <th className="w-[14%] px-6 py-3.5">ORA</th>
                    <th className="w-[9%] px-3 py-3.5">COPIL</th>
                    <th className="w-[9%] px-3 py-3.5">TERAPEUT</th>
                    <th className="w-[13%] px-3 py-3.5">TIP</th>
                    <th className="w-[20%] px-3 py-3.5">STATUS</th>
                    <th className="w-[35%] px-3 py-3.5 pr-6 text-right">ACȚIUNI</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EEF1F5]">
                  {vizibile.map(({ p, st }) => (
                    <tr key={p.id} className={`align-top transition hover:bg-[#F2F8FD] ${st === "anulata" ? "text-slate-400" : ""}`}>
                      <td className="px-6 py-4">
                        <div className="font-semibold tabular-nums">{interval(p.start_planned, p.end_planned)}</div>
                        <div className="text-xs text-slate-500">{p.planned_minutes} min planificat</div>
                        {p.rescheduled && (
                          <div className="mt-1 text-xs text-slate-500">
                            Inițial {interval(p.original_start_planned, p.original_end_planned)}
                            {p.original_therapist_name ? ` · ${p.original_therapist_name}` : ""}
                          </div>
                        )}
                      </td>
                      <td className="px-3 py-4 font-bold">{p.child_name}</td>
                      <td className="px-3 py-4">{p.therapist_name}</td>
                      <td className="px-3 py-4 text-slate-500">{p.is_group ? `Grup (${p.group_children.join(" + ")})` : "Individuală"}</td>
                      <td className="px-3 py-4">
                        <div className="flex flex-wrap gap-1.5">
                          <span className={`rounded-full px-3 py-1 text-[13px] font-bold ${chipStatus[st]}`}>{etichetaStatus[st]}</span>
                        </div>
                        {p.session && p.session.status !== "ANULATA" && (
                          <div className="mt-1.5 text-xs text-slate-600">
                            Real {interval(p.session.start_real, p.session.end_real)}
                            {p.session.real_minutes != null && ` · ${p.session.real_minutes} min`}
                          </div>
                        )}
                        {p.session?.pending_review.length ? (
                          <div className="mt-1 text-xs text-brand-orange-dark">De aprobat: {p.session.pending_review.join(", ")}</div>
                        ) : null}
                        {(motivAnulare(p) || p.status_reason) && (
                          <div className="mt-1.5 text-xs text-slate-500">
                            {motivAnulare(p) && <b>{motivAnulare(p)}. </b>}
                            {p.status_reason && `„${p.status_reason}”`}
                          </div>
                        )}
                      </td>
                      <td className="px-3 py-4 pr-6">
                        {st === "programata" && !p.session && (
                          <div className="flex flex-wrap justify-end gap-2">
                            {[
                              { tip: "modifica" as const, t: "Modifică", I: Pencil },
                              { tip: "anulare" as const, t: "Anulează", I: Ban },
                              { tip: "absent" as const, t: "Absent", I: UserX },
                              { tip: "plecare" as const, t: "Pleacă mai devreme", I: Clock4 },
                            ].map(({ tip, t, I }) => (
                              <button
                                key={tip}
                                type="button"
                                onClick={() => deschide({ tip, p })}
                                className="flex h-9 items-center gap-1.5 rounded-lg border border-[#D5DCE5] bg-white px-3 text-[13px] font-semibold transition hover:border-primary hover:bg-sky-50"
                              >
                                <I className="size-4" /> {t}
                              </button>
                            ))}
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </main>

      <Dialog open={importDeschis} onOpenChange={setImportDeschis}>
        <DialogContent className="sm:max-w-3xl">
          <DialogHeader>
            <DialogTitle>Încarcă orar din Excel</DialogTitle>
            <DialogDescription>Fișierul se verifică întâi; se salvează doar după confirmare.</DialogDescription>
          </DialogHeader>
          <ImportOrar
            zi={zi}
            onGata={(ziua) => {
              setImportDeschis(false);
              toast.success("Orarul a fost importat.");
              if (ziua === zi) incarca();
              else setZi(ziua);
            }}
            onRenunta={() => setImportDeschis(false)}
          />
        </DialogContent>
      </Dialog>

      <Dialog open={dialog !== null} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>{dialog ? titluDialog[dialog.tip] : ""}</DialogTitle>
            <DialogDescription>
              {dialog?.tip === "adauga" && "Doi sau mai mulți copii = ședință de grup (doar combinații aprobate). Regulile de orar se verifică automat."}
              {dialog && dialog.tip !== "adauga" && `${dialog.p.child_name} · ${interval(dialog.p.start_planned, dialog.p.end_planned)} · ${dialog.p.therapist_name}. `}
              {dialog?.tip === "absent" && "Marchează absența doar după ce ai clarificat cu familia. Lipsa unui start nu înseamnă automat absență."}
              {dialog?.tip === "anulare" && "Programarea dispare din lista terapeutului și rămâne în raport, cu motivul."}
              {dialog?.tip === "modifica" && "Programarea inițială se păstrează în istoric."}
              {dialog?.tip === "plecare" && "Programarea în curs se scurtează, cele de după se anulează (de familie)."}
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4">
            {dialog?.tip === "adauga" && (
              <div className="space-y-1.5">
                <span className="text-sm font-medium">Copii</span>
                <div className="flex flex-wrap gap-1.5">
                  {copii.map((c) => {
                    const ales = copiiAlesi.includes(c.id);
                    return (
                      <button
                        key={c.id}
                        type="button"
                        aria-pressed={ales}
                        onClick={() => setCopiiAlesi((l) => (ales ? l.filter((x) => x !== c.id) : [...l, c.id]))}
                        className={`rounded-full border px-3 py-1 text-sm transition ${
                          ales ? "border-primary bg-primary/10 text-primary" : "border-slate-200 hover:border-primary/40"
                        }`}
                      >
                        {c.full_name}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {(dialog?.tip === "adauga" || dialog?.tip === "modifica") && (
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5 sm:col-span-2">
                  <label htmlFor="terapeut" className="text-sm font-medium">
                    Terapeut
                  </label>
                  <select id="terapeut" className={selectClass} value={terapeut} onChange={(e) => setTerapeut(e.target.value ? Number(e.target.value) : "")}>
                    <option value="">Alege terapeutul</option>
                    {terapeuti.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.full_name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <label htmlFor="data" className="text-sm font-medium">
                    Data
                  </label>
                  <Input id="data" type="date" value={data} onChange={(e) => setData(e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <label htmlFor="ora1" className="text-sm font-medium">
                    Început
                  </label>
                  <Input id="ora1" type="time" step={300} value={ora1} onChange={(e) => setOra1(e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <label htmlFor="ora2" className="text-sm font-medium">
                    Final
                  </label>
                  <Input id="ora2" type="time" step={300} value={ora2} onChange={(e) => setOra2(e.target.value)} />
                </div>
                {dialog?.tip === "modifica" && dialog.p.is_group && (
                  <label className="flex items-center gap-2 text-sm sm:col-span-2">
                    <input type="checkbox" checked={totGrupul} onChange={(e) => setTotGrupul(e.target.checked)} className="size-4 accent-[#2F7FC1]" />
                    Mută tot grupul ({dialog.p.group_children.join(" + ")}); altfel copilul iese din grup
                  </label>
                )}
              </div>
            )}

            {dialog?.tip === "plecare" && (
              <div className="space-y-1.5">
                <label htmlFor="ora-plecare" className="text-sm font-medium">
                  Pleacă la ora
                </label>
                <Input id="ora-plecare" type="time" step={300} value={ora2} onChange={(e) => setOra2(e.target.value)} />
              </div>
            )}

            {dialog?.tip === "anulare" && (
              <div className="flex flex-wrap gap-2">
                {(
                  [
                    ["familie", "Anulat de familie"],
                    ["asociatie", "Anulat de asociație"],
                  ] as const
                ).map(([k, t]) => (
                  <button
                    key={k}
                    type="button"
                    aria-pressed={cine === k}
                    onClick={() => {
                      setCine(k);
                      setMotiv(t);
                    }}
                    className={`rounded-full border px-3 py-1 text-sm transition ${
                      cine === k ? "border-primary bg-primary/10 text-primary" : "border-slate-200 hover:border-primary/40"
                    }`}
                  >
                    {t}
                  </button>
                ))}
              </div>
            )}

            <div className="space-y-1.5">
              <label htmlFor="motiv" className="text-sm font-medium">
                {dialog?.tip === "adauga" ? "Notă (opțional)" : "Motiv"} {motivObligatoriu && <span className="text-rose-600">*</span>}
              </label>
              <Textarea
                id="motiv"
                placeholder={
                  dialog?.tip === "absent"
                    ? "Ex: copilul nu s-a prezentat, familia nu a anunțat"
                    : dialog?.tip === "plecare"
                      ? "Ex: părintele îl ia la 13:00"
                      : dialog?.tip === "modifica"
                        ? "Ex: mutat la cererea familiei"
                        : "Detalii"
                }
                value={motiv}
                onChange={(ev) => setMotiv(ev.target.value)}
              />
            </div>
            <Probleme lista={erori} />
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setDialog(null)}>
              Renunță
            </Button>
            <Button onClick={confirma} disabled={!poateConfirma}>
              {trimit ? "Se salvează…" : "Confirmă"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
