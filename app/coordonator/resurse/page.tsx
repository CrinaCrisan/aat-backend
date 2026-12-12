"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Plus, Trash2, Wand2 } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { PageHero } from "@/components/aat/page-hero";
import { api, del, errorMessage, patch, post, put } from "@/lib/api";
import { useUser } from "@/lib/auth";
import { ZILE, dataScurta, ziIso } from "@/lib/format";
import type { CopilApi, GrupApi, Interval, PerecheApi, TerapeutApi, ZiLiberaApi } from "@/lib/types";

type Tab = "terapeuti" | "copii" | "grupuri" | "concedii";
type Bloc = Interval & { note: string | null };
type Editare =
  | { tip: "program"; t: TerapeutApi }
  | { tip: "blocaje"; t: TerapeutApi }
  | { tip: "copii-terapeut"; t: TerapeutApi }
  | { tip: "norma"; t: TerapeutApi }
  | { tip: "disponibilitate"; c: CopilApi }
  | { tip: "terapeut-nou" }
  | { tip: "copil-nou" }
  | { tip: "grup-nou" }
  | { tip: "grup-terapeuti"; g: GrupApi }
  | null;

const selectClass =
  "h-9 w-full rounded-md border border-input bg-white px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50";
const TIP_LIBER = { CONCEDIU: "Concediu", MEDICAL: "Medical", NELUCRATOR: "Zi nelucrătoare" } as const;

function rezumat(lista?: Interval[]) {
  if (!lista || lista.length === 0) return "fără limite";
  return lista.map((i) => `${ZILE[i.weekday].slice(0, 2)} ${i.start_time}–${i.end_time}`).join(", ");
}

function Chips({ toate, alese, onChange }: { toate: { id: number; nume: string }[]; alese: number[]; onChange: (l: number[]) => void }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {toate.map((x) => {
        const ales = alese.includes(x.id);
        return (
          <button
            key={x.id}
            type="button"
            aria-pressed={ales}
            onClick={() => onChange(ales ? alese.filter((i) => i !== x.id) : [...alese, x.id])}
            className={`rounded-full border px-3 py-1 text-sm transition ${ales ? "border-primary bg-primary/10 text-primary" : "border-slate-200 hover:border-primary/40"}`}
          >
            {x.nume}
          </button>
        );
      })}
    </div>
  );
}

// Un interval pe zi (luni–vineri); zilele debifate = nu lucrează / nu e disponibil
function EditorSaptamana({ valoare, onChange }: { valoare: (Interval | null)[]; onChange: (v: (Interval | null)[]) => void }) {
  return (
    <div className="space-y-2">
      {valoare.map((v, wd) => (
        <div key={wd} className="grid grid-cols-[110px_1fr_1fr] items-center gap-2">
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={!!v}
              onChange={(e) => {
                const n = [...valoare];
                n[wd] = e.target.checked ? { weekday: wd, start_time: "08:00", end_time: "18:30" } : null;
                onChange(n);
              }}
              className="size-4 accent-[#2F7FC1]"
            />
            {ZILE[wd]}
          </label>
          <Input type="time" disabled={!v} value={v?.start_time ?? ""} onChange={(e) => { const n = [...valoare]; n[wd] = { ...v!, start_time: e.target.value }; onChange(n); }} />
          <Input type="time" disabled={!v} value={v?.end_time ?? ""} onChange={(e) => { const n = [...valoare]; n[wd] = { ...v!, end_time: e.target.value }; onChange(n); }} />
        </div>
      ))}
    </div>
  );
}

function Sectiune({ titlu, descriere, actiuni, children }: { titlu: string; descriere?: ReactNode; actiuni?: ReactNode; children: ReactNode }) {
  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
        <div>
          <CardTitle>{titlu}</CardTitle>
          {descriere && <CardDescription className="mt-1">{descriere}</CardDescription>}
        </div>
        {actiuni}
      </CardHeader>
      <CardContent className="p-0">{children}</CardContent>
    </Card>
  );
}

export default function Resurse() {
  const token = useUser().user?.token;
  const [tab, setTab] = useState<Tab>("terapeuti");
  const [terapeuti, setTerapeuti] = useState<TerapeutApi[]>([]);
  const [copii, setCopii] = useState<CopilApi[]>([]);
  const [grupuri, setGrupuri] = useState<GrupApi[]>([]);
  const [perechi, setPerechi] = useState<PerecheApi[]>([]);
  const [libere, setLibere] = useState<ZiLiberaApi[]>([]);
  const [speciale, setSpeciale] = useState<{ id: number; date: string; as_weekday: number; note: string | null }[]>([]);
  const [special, setSpecial] = useState(() => ({ date: ziIso(), as_weekday: 4, note: "" }));
  const [edit, setEdit] = useState<Editare>(null);

  // stări pentru formulare
  const [saptamana, setSaptamana] = useState<(Interval | null)[]>([]);
  const [blocuri, setBlocuri] = useState<Bloc[]>([]);
  const [alese, setAlese] = useState<number[]>([]);
  const [alese2, setAlese2] = useState<number[]>([]);
  const [text1, setText1] = useState("");
  const [text2, setText2] = useState("");
  const [text3, setText3] = useState("");
  const [nr1, setNr1] = useState("");
  const [nr2, setNr2] = useState("");
  const [bifat, setBifat] = useState(false);
  const [pereche, setPereche] = useState<[number | "", number | ""]>(["", ""]);
  const [liber, setLiber] = useState(() => ({ therapist_id: "", type: "CONCEDIU", date_from: ziIso(), date_to: ziIso(), note: "" }));

  const incarca = useCallback(async () => {
    if (!token) return;
    try {
      const [t, c, g, p, l, z] = await Promise.all([
        api<TerapeutApi[]>("/therapists?details=true", {}, token),
        api<CopilApi[]>("/children?details=true", {}, token),
        api<GrupApi[]>("/groups", {}, token),
        api<PerecheApi[]>("/forbidden-pairs", {}, token),
        api<ZiLiberaApi[]>("/days-off", {}, token),
        api<{ id: number; date: string; as_weekday: number; note: string | null }[]>("/day-overrides", {}, token),
      ]);
      setSpeciale(z);
      setTerapeuti(t);
      setCopii(c);
      setGrupuri(g);
      setPerechi(p);
      setLibere(l);
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }, [token]);

  useEffect(() => {
    const t = setTimeout(incarca, 0);
    return () => clearTimeout(t);
  }, [incarca]);

  const listaCopii = copii.filter((c) => c.is_active).map((c) => ({ id: c.id, nume: c.full_name }));
  const listaTerapeuti = terapeuti.filter((t) => t.is_active).map((t) => ({ id: t.id, nume: t.full_name }));
  const numeCopil = (id: number) => copii.find((c) => c.id === id)?.full_name ?? `#${id}`;

  function deschide(e: NonNullable<Editare>) {
    const din = (lista?: Interval[]) => Array.from({ length: 5 }, (_, wd) => lista?.find((i) => i.weekday === wd) ?? null);
    if (e.tip === "program") setSaptamana(din(e.t.availability));
    if (e.tip === "disponibilitate") setSaptamana(din(e.c.availability));
    if (e.tip === "blocaje") setBlocuri((e.t.blocks ?? []).map(({ weekday, start_time, end_time, note }) => ({ weekday, start_time, end_time, note })));
    if (e.tip === "copii-terapeut") setAlese(e.t.child_ids ?? []);
    if (e.tip === "norma") {
      setNr1(String(e.t.contract_hours_per_day ?? ""));
      setNr2(String(e.t.therapy_hours_per_day ?? ""));
    }
    if (e.tip === "grup-terapeuti") setAlese2(e.g.therapist_ids);
    if (e.tip === "terapeut-nou" || e.tip === "copil-nou") {
      setText1("");
      setText2("");
      setText3("");
      setNr1("");
      setNr2("");
    }
    if (e.tip === "grup-nou") {
      setAlese([]);
      setAlese2([]);
      setBifat(true);
    }
    setEdit(e);
  }

  async function salveaza(fn: () => Promise<unknown>, mesaj: string, inchide = true) {
    try {
      await fn();
      toast.success(mesaj);
      if (inchide) setEdit(null);
    } catch (e) {
      toast.error(errorMessage(e));
    }
    incarca();
  }

  function confirma() {
    if (!edit) return;
    const zile = saptamana.filter((x): x is Interval => !!x);
    const num = (s: string) => (s.trim() === "" ? null : Number(s.replace(",", ".")));
    switch (edit.tip) {
      case "program":
        return salveaza(() => put(`/therapists/${edit.t.id}/availability`, zile, token), "Programul de lucru a fost salvat.");
      case "disponibilitate":
        return salveaza(() => put(`/children/${edit.c.id}/availability`, zile, token), "Disponibilitatea copilului a fost salvată. Verifică Planificare → Probleme în orar.");
      case "blocaje":
        return salveaza(() => put(`/therapists/${edit.t.id}/blocks`, blocuri, token), "Intervalele blocate au fost salvate.");
      case "copii-terapeut":
        return salveaza(() => put(`/therapists/${edit.t.id}/children`, alese, token), "Relațiile copil–terapeut au fost salvate.");
      case "norma":
        return salveaza(
          () => patch(`/therapists/${edit.t.id}`, { contract_hours_per_day: num(nr1), therapy_hours_per_day: num(nr2) }, token),
          "Norma a fost salvată."
        );
      case "terapeut-nou":
        return salveaza(
          () =>
            post(
              "/therapists",
              { full_name: text1.trim(), email: text2.trim(), password: text3, contract_hours_per_day: num(nr1), therapy_hours_per_day: num(nr2) },
              token
            ),
          "Contul terapeutului a fost creat."
        );
      case "copil-nou":
        return salveaza(() => post("/children", { full_name: text1.trim() }, token), "Copilul a fost adăugat.");
      case "grup-nou":
        return salveaza(() => post("/groups", { child_ids: alese, therapist_ids: alese2, approved: bifat }, token), "Grupul a fost creat.");
      case "grup-terapeuti":
        return salveaza(() => patch(`/groups/${edit.g.id}`, { therapist_ids: alese2 }, token), "Terapeuții grupului au fost salvați.");
    }
  }

  const titluri: Record<NonNullable<Editare>["tip"], string> = {
    program: "Programul de lucru",
    blocaje: "Intervale blocate",
    "copii-terapeut": "Copiii cu care lucrează",
    norma: "Norma",
    disponibilitate: "Disponibilitatea copilului",
    "terapeut-nou": "Terapeut nou",
    "copil-nou": "Copil nou",
    "grup-nou": "Grup nou",
    "grup-terapeuti": "Terapeuții care pot lua grupul",
  };

  const taburi: { k: Tab; t: string }[] = [
    { k: "terapeuti", t: `Terapeuți (${terapeuti.length})` },
    { k: "copii", t: `Copii (${copii.length})` },
    { k: "grupuri", t: `Grupuri (${grupuri.length})` },
    { k: "concedii", t: `Concedii și zile libere (${libere.length})` },
  ];

  return (
    <>
      <PageHero
        eticheta="RESURSE"
        titlu={
          <>
            Reguli de <span className="text-brand-orange">orar</span>
          </>
        }
        subtitlu="Program și blocaje ale terapeuților, relații copil–terapeut, disponibilitatea copiilor, grupuri aprobate și concedii."
      />
      <main className="mx-auto -mt-20 max-w-[1240px] space-y-5 px-6 pb-14 md:px-10">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-white px-5 py-4 shadow-[0_16px_40px_rgba(18,26,46,0.12)]">
          <div className="flex flex-wrap gap-1 rounded-xl bg-[#EEF1F5] p-1">
            {taburi.map((t) => (
              <button
                key={t.k}
                onClick={() => setTab(t.k)}
                className={`h-10 rounded-[9px] px-4 text-sm transition ${tab === t.k ? "bg-primary font-bold text-white" : "font-semibold text-slate-600 hover:bg-[#E1E7EF]"}`}
              >
                {t.t}
              </button>
            ))}
          </div>
          <Button
            variant="outline"
            onClick={() =>
              salveaza(() => post("/rules/demo", {}, token), "Regulile din foaia „Reguli demo” au fost aplicate (fără să șteargă modificările tale).", false)
            }
          >
            <Wand2 className="size-4" /> Aplică regulile demo
          </Button>
        </div>

        {tab === "terapeuti" && (
          <Sectiune
            titlu="Terapeuți"
            descriere="Emailul este contul de login. Fără relații copil–terapeut definite, terapeutul poate lucra cu orice copil."
            actiuni={<Button onClick={() => deschide({ tip: "terapeut-nou" })}><Plus className="size-4" /> Terapeut nou</Button>}
          >
            <div className="overflow-x-auto">
              <table className="w-full min-w-[960px] text-sm">
                <thead className="border-y bg-slate-50 text-left text-xs text-muted-foreground">
                  <tr>
                    <th className="px-6 py-2 font-medium">Terapeut</th>
                    <th className="px-3 py-2 font-medium">Normă</th>
                    <th className="px-3 py-2 font-medium">Program</th>
                    <th className="px-3 py-2 font-medium">Intervale blocate</th>
                    <th className="px-6 py-2 font-medium">Copii</th>
                  </tr>
                </thead>
                <tbody className="divide-y align-top">
                  {terapeuti.map((t) => (
                    <tr key={t.id} className={t.is_active ? "" : "opacity-50"}>
                      <td className="px-6 py-3">
                        <div className="font-medium">{t.full_name}</div>
                        <code className="text-xs text-muted-foreground">{t.email}</code>
                        {!t.is_active && <Badge className="ml-2 bg-slate-100 text-slate-600">inactiv</Badge>}
                      </td>
                      <td className="px-3 py-3">
                        <button className="text-left hover:text-primary" onClick={() => deschide({ tip: "norma", t })}>
                          {t.contract_hours_per_day != null ? `${t.contract_hours_per_day} h contract/zi` : "—"}
                          <br />
                          {t.therapy_hours_per_day != null ? `${t.therapy_hours_per_day} h terapie/zi (${t.therapy_hours_per_day * 5} h/săpt.)` : "editează"}
                        </button>
                      </td>
                      <td className="px-3 py-3">
                        <button className="text-left hover:text-primary" onClick={() => deschide({ tip: "program", t })}>
                          {rezumat(t.availability)}
                        </button>
                      </td>
                      <td className="px-3 py-3">
                        <button className="text-left hover:text-primary" onClick={() => deschide({ tip: "blocaje", t })}>
                          {(t.blocks ?? []).length === 0
                            ? "niciunul"
                            : (t.blocks ?? []).map((b) => (
                                <div key={b.id}>
                                  {ZILE[b.weekday]} {b.start_time}–{b.end_time}
                                  {b.needs_clarification && <span className="text-amber-700"> · de clarificat</span>}
                                </div>
                              ))}
                        </button>
                      </td>
                      <td className="px-6 py-3">
                        <button className="text-left hover:text-primary" onClick={() => deschide({ tip: "copii-terapeut", t })}>
                          {(t.child_ids ?? []).length ? (t.child_ids ?? []).map(numeCopil).join(", ") : "oricare (nerestricționat)"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Sectiune>
        )}

        {tab === "copii" && (
          <Sectiune
            titlu="Copii"
            descriere="Disponibilitatea copilului e respectată la import, programare și redistribuire (ex. A.S. doar după 14:00)."
            actiuni={<Button onClick={() => deschide({ tip: "copil-nou" })}><Plus className="size-4" /> Copil nou</Button>}
          >
            <ul className="divide-y">
              {copii.map((c) => (
                <li key={c.id} className="flex flex-wrap items-center justify-between gap-3 px-6 py-3 text-sm">
                  <div>
                    <div className="font-medium">{c.full_name}</div>
                    <div className="text-muted-foreground">Disponibil: {rezumat(c.availability)}</div>
                  </div>
                  <Button variant="outline" size="sm" onClick={() => deschide({ tip: "disponibilitate", c })}>
                    Editează disponibilitatea
                  </Button>
                </li>
              ))}
            </ul>
          </Sectiune>
        )}

        {tab === "grupuri" && (
          <>
            <Sectiune
              titlu="Grupuri"
              descriere="Doar grupurile aprobate pot fi programate. Fiecare copil are propria ședință; terapeutul are o oră de activitate."
              actiuni={<Button onClick={() => deschide({ tip: "grup-nou" })}><Plus className="size-4" /> Grup nou</Button>}
            >
              <ul className="divide-y">
                {grupuri.map((g) => (
                  <li key={g.id} className="flex flex-wrap items-center justify-between gap-3 px-6 py-3 text-sm">
                    <div>
                      <div className="font-medium">
                        {g.children.join(" + ")}{" "}
                        {g.approved ? (
                          <Badge className="bg-emerald-50 text-emerald-700">aprobat</Badge>
                        ) : (
                          <Badge className="bg-amber-50 text-amber-800">neaprobat</Badge>
                        )}
                      </div>
                      <button className="text-muted-foreground hover:text-primary" onClick={() => deschide({ tip: "grup-terapeuti", g })}>
                        Terapeuți: {g.therapists.length ? g.therapists.join(", ") : "oricare compatibil"}
                      </button>
                    </div>
                    <Button
                      variant={g.approved ? "outline" : "default"}
                      size="sm"
                      onClick={() => salveaza(() => patch(`/groups/${g.id}`, { approved: !g.approved }, token), g.approved ? "Aprobarea a fost retrasă." : "Grupul a fost aprobat.", false)}
                    >
                      {g.approved ? "Retrage aprobarea" : "Aprobă grupul"}
                    </Button>
                  </li>
                ))}
              </ul>
            </Sectiune>
            <Sectiune titlu="Perechi interzise" descriere="Acești copii nu pot fi niciodată în același grup (ex. D.B. + D.C.).">
              <ul className="divide-y">
                {perechi.map((p) => (
                  <li key={p.id} className="flex items-center justify-between px-6 py-2.5 text-sm">
                    <span className="font-medium">{p.children.join(" + ")}</span>
                    <Button variant="ghost" size="icon-sm" aria-label="Șterge" onClick={() => salveaza(() => del(`/forbidden-pairs/${p.id}`, token), "Perechea a fost ștearsă.", false)}>
                      <Trash2 className="size-4" />
                    </Button>
                  </li>
                ))}
                <li className="flex flex-wrap items-center gap-2 px-6 py-3">
                  {[0, 1].map((i) => (
                    <select
                      key={i}
                      className={`${selectClass} max-w-40`}
                      value={pereche[i]}
                      onChange={(e) => {
                        const n: [number | "", number | ""] = [...pereche];
                        n[i] = e.target.value ? Number(e.target.value) : "";
                        setPereche(n);
                      }}
                    >
                      <option value="">Copil</option>
                      {listaCopii.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.nume}
                        </option>
                      ))}
                    </select>
                  ))}
                  <Button
                    variant="outline"
                    disabled={!pereche[0] || !pereche[1] || pereche[0] === pereche[1]}
                    onClick={() =>
                      salveaza(() => post("/forbidden-pairs", { child_a_id: pereche[0], child_b_id: pereche[1] }, token), "Perechea a fost interzisă.", false).then(() =>
                        setPereche(["", ""])
                      )
                    }
                  >
                    Interzice perechea
                  </Button>
                </li>
              </ul>
            </Sectiune>
          </>
        )}

        {tab === "concedii" && (
          <>
          <Sectiune titlu="Concedii, medical și zile nelucrătoare" descriere="Apar separat în rapoarte și export. Terapeutul în concediu nu poate fi programat.">
            <ul className="divide-y">
              {libere.map((d) => (
                <li key={d.id} className="flex flex-wrap items-center justify-between gap-2 px-6 py-2.5 text-sm">
                  <span>
                    <b>{d.therapist ?? "Toată asociația"}</b> · {TIP_LIBER[d.type]} · {dataScurta(d.date_from)}
                    {d.date_to !== d.date_from && ` – ${dataScurta(d.date_to)}`}
                    {d.note && <span className="text-muted-foreground"> · {d.note}</span>}
                  </span>
                  <Button variant="ghost" size="icon-sm" aria-label="Șterge" onClick={() => salveaza(() => del(`/days-off/${d.id}`, token), "Înregistrarea a fost ștearsă.", false)}>
                    <Trash2 className="size-4" />
                  </Button>
                </li>
              ))}
              <li className="grid gap-2 px-6 py-3 md:grid-cols-6">
                <select className={selectClass} value={liber.therapist_id} onChange={(e) => setLiber({ ...liber, therapist_id: e.target.value })}>
                  <option value="">Toată asociația</option>
                  {listaTerapeuti.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.nume}
                    </option>
                  ))}
                </select>
                <select className={selectClass} value={liber.type} onChange={(e) => setLiber({ ...liber, type: e.target.value })}>
                  {Object.entries(TIP_LIBER).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
                <Input type="date" value={liber.date_from} onChange={(e) => setLiber({ ...liber, date_from: e.target.value, date_to: e.target.value > liber.date_to ? e.target.value : liber.date_to })} />
                <Input type="date" value={liber.date_to} onChange={(e) => setLiber({ ...liber, date_to: e.target.value })} />
                <Input placeholder="Notă" value={liber.note} onChange={(e) => setLiber({ ...liber, note: e.target.value })} />
                <Button
                  onClick={() =>
                    salveaza(
                      () =>
                        post(
                          "/days-off",
                          { ...liber, therapist_id: liber.therapist_id ? Number(liber.therapist_id) : null, note: liber.note || null },
                          token
                        ),
                      "Ziua liberă a fost adăugată.",
                      false
                    )
                  }
                >
                  Adaugă
                </Button>
              </li>
            </ul>
          </Sectiune>
          <Sectiune
            titlu="Zile lucrate după programul altei zile"
            descriere="Ex.: o sâmbătă de recuperare sau ziua demo copiată din Excel. Regulile (program, blocaje, disponibilitate) se iau din ziua aleasă."
          >
            <ul className="divide-y">
              {speciale.map((z) => (
                <li key={z.id} className="flex flex-wrap items-center justify-between gap-2 px-6 py-2.5 text-sm">
                  <span>
                    <b>{dataScurta(z.date)}</b> se lucrează după programul de <b>{ZILE[z.as_weekday]}</b>
                    {z.note && <span className="text-muted-foreground"> · {z.note}</span>}
                  </span>
                  <Button variant="ghost" size="icon-sm" aria-label="Șterge" onClick={() => salveaza(() => del(`/day-overrides/${z.id}`, token), "Ziua specială a fost ștearsă.", false)}>
                    <Trash2 className="size-4" />
                  </Button>
                </li>
              ))}
              <li className="grid gap-2 px-6 py-3 md:grid-cols-4">
                <Input type="date" value={special.date} onChange={(e) => setSpecial({ ...special, date: e.target.value })} />
                <select className={selectClass} value={special.as_weekday} onChange={(e) => setSpecial({ ...special, as_weekday: Number(e.target.value) })}>
                  {ZILE.slice(0, 5).map((z, i) => (
                    <option key={z} value={i}>
                      după programul de {z}
                    </option>
                  ))}
                </select>
                <Input placeholder="Notă" value={special.note} onChange={(e) => setSpecial({ ...special, note: e.target.value })} />
                <Button onClick={() => salveaza(() => post("/day-overrides", { ...special, note: special.note || null }, token), "Ziua specială a fost salvată.", false)}>
                  Salvează
                </Button>
              </li>
            </ul>
          </Sectiune>
          </>
        )}
      </main>

      <Dialog open={edit !== null} onOpenChange={(o) => !o && setEdit(null)}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>{edit ? titluri[edit.tip] : ""}</DialogTitle>
            <DialogDescription>
              {edit && "t" in edit && edit.t.full_name}
              {edit && "c" in edit && edit.c.full_name}
              {edit && "g" in edit && edit.g.children.join(" + ")}
              {(edit?.tip === "program" || edit?.tip === "disponibilitate") && " · zilele debifate = indisponibil. Nicio zi bifată = fără limite."}
              {edit?.tip === "copii-terapeut" && " · nicio selecție = poate lucra cu orice copil."}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            {(edit?.tip === "program" || edit?.tip === "disponibilitate") && <EditorSaptamana valoare={saptamana} onChange={setSaptamana} />}
            {edit?.tip === "blocaje" && (
              <div className="space-y-2">
                {blocuri.map((b, i) => (
                  <div key={i} className="grid grid-cols-[1fr_1fr_1fr_auto] gap-2">
                    <select className={selectClass} value={b.weekday} onChange={(e) => setBlocuri(blocuri.map((x, j) => (j === i ? { ...x, weekday: Number(e.target.value) } : x)))}>
                      {ZILE.slice(0, 5).map((z, wd) => (
                        <option key={z} value={wd}>
                          {z}
                        </option>
                      ))}
                    </select>
                    <Input type="time" value={b.start_time} onChange={(e) => setBlocuri(blocuri.map((x, j) => (j === i ? { ...x, start_time: e.target.value } : x)))} />
                    <Input type="time" value={b.end_time} onChange={(e) => setBlocuri(blocuri.map((x, j) => (j === i ? { ...x, end_time: e.target.value } : x)))} />
                    <Button variant="ghost" size="icon" aria-label="Șterge" onClick={() => setBlocuri(blocuri.filter((_, j) => j !== i))}>
                      <Trash2 className="size-4" />
                    </Button>
                  </div>
                ))}
                <Button variant="outline" size="sm" onClick={() => setBlocuri([...blocuri, { weekday: 0, start_time: "16:00", end_time: "18:30", note: null }])}>
                  <Plus className="size-4" /> Interval blocat
                </Button>
              </div>
            )}
            {edit?.tip === "copii-terapeut" && <Chips toate={listaCopii} alese={alese} onChange={setAlese} />}
            {(edit?.tip === "norma" || edit?.tip === "terapeut-nou") && (
              <div className="grid gap-3 sm:grid-cols-2">
                {edit?.tip === "terapeut-nou" && (
                  <>
                    <Input placeholder="Nume (ex. A.A.)" value={text1} onChange={(e) => setText1(e.target.value)} />
                    <Input placeholder="Email (cont)" type="email" value={text2} onChange={(e) => setText2(e.target.value)} />
                    <Input placeholder="Parolă (min. 8 caractere)" type="password" value={text3} onChange={(e) => setText3(e.target.value)} className="sm:col-span-2" />
                  </>
                )}
                <label className="space-y-1 text-sm">
                  <span>Ore contract / zi</span>
                  <Input inputMode="decimal" value={nr1} onChange={(e) => setNr1(e.target.value)} />
                </label>
                <label className="space-y-1 text-sm">
                  <span>Ore terapie / zi</span>
                  <Input inputMode="decimal" value={nr2} onChange={(e) => setNr2(e.target.value)} />
                </label>
              </div>
            )}
            {edit?.tip === "copil-nou" && <Input placeholder="Nume (ex. A.C.)" value={text1} onChange={(e) => setText1(e.target.value)} />}
            {edit?.tip === "grup-nou" && (
              <>
                <p className="text-sm font-medium">Copii</p>
                <Chips toate={listaCopii} alese={alese} onChange={setAlese} />
                <p className="text-sm font-medium">Terapeuți permiși (gol = oricare compatibil)</p>
                <Chips toate={listaTerapeuti} alese={alese2} onChange={setAlese2} />
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={bifat} onChange={(e) => setBifat(e.target.checked)} className="size-4 accent-[#2F7FC1]" />
                  Aprobat de coordonator
                </label>
              </>
            )}
            {edit?.tip === "grup-terapeuti" && <Chips toate={listaTerapeuti} alese={alese2} onChange={setAlese2} />}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setEdit(null)}>
              Renunță
            </Button>
            <Button
              onClick={confirma}
              disabled={
                (edit?.tip === "terapeut-nou" && (!text1.trim() || !text2.trim() || text3.length < 8)) ||
                (edit?.tip === "copil-nou" && !text1.trim()) ||
                (edit?.tip === "grup-nou" && alese.length < 2)
              }
            >
              Salvează
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
