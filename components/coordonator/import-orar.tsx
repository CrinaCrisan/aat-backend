"use client";

import { useState } from "react";
import { FileSpreadsheet } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorMessage, upload } from "@/lib/api";
import { useUser } from "@/lib/auth";
import { ZILE, dataScurta, mutaZi, ziDinSaptamana } from "@/lib/format";

type Rezultat = {
  dry_run: boolean;
  mode: string;
  date_from: string;
  date_to: string;
  dates: string[];
  appointments_created: number;
  duplicates_skipped: number;
  conflicts_skipped: number;
  children_created: string[];
  accounts: { name: string; email: string; password: string }[];
  groups_created: string[];
  rules_applied: boolean;
  blocks_imported: number;
  impossible: { when: string; therapist: string; children: string[]; source: string; reasons: string[] }[];
  warnings: string[];
};

type Mod = "luna" | "saptamani" | "zi";

const selectClass =
  "h-9 w-full rounded-md border border-input bg-white px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50";

export default function ImportOrar({ zi, onGata, onRenunta }: { zi: string; onGata: (ziua: string) => void; onRenunta: () => void }) {
  const token = useUser().user?.token;
  const luni = mutaZi(zi, -ziDinSaptamana(zi));
  const [fisier, setFisier] = useState<File | null>(null);
  const [foaie, setFoaie] = useState("Demo 10 copii");
  const [mod, setMod] = useState<Mod>("luna");
  const [saptamana, setSaptamana] = useState(ziDinSaptamana(zi) >= 5 ? mutaZi(luni, 7) : luni);
  const [ziExcel, setZiExcel] = useState(Math.min(4, ziDinSaptamana(zi)));
  const [dataTinta, setDataTinta] = useState(zi);
  const [reguli, setReguli] = useState(true);
  const [r, setR] = useState<Rezultat | null>(null);
  const [eroare, setEroare] = useState("");
  const [lucrez, setLucrez] = useState(false);

  const reseteaza = () => setR(null);

  async function trimite(dryRun: boolean) {
    if (!fisier) return;
    const corp = new FormData();
    corp.append("file", fisier);
    const p = new URLSearchParams({ dry_run: String(dryRun), sheet: foaie, mode: mod, apply_demo_rules: String(reguli) });
    if (mod === "zi") {
      p.set("target_date", dataTinta);
      p.set("source_weekday", String(ziExcel));
      p.set("skip_past", "false");
    } else {
      p.set("week_start", saptamana);
    }
    setEroare("");
    setLucrez(true);
    try {
      const data = await upload<Rezultat>(`/schedule/import?${p}`, corp, token);
      if (dryRun) setR(data);
      else onGata(data.dates[0] ?? data.date_from);
    } catch (e) {
      setEroare(errorMessage(e));
    } finally {
      setLucrez(false);
    }
  }

  return (
    <div className="space-y-4 text-sm">
      <label className="flex w-fit cursor-pointer items-center gap-2 rounded-lg border border-dashed border-primary/40 bg-primary/5 px-4 py-3 text-sm font-medium text-primary hover:bg-primary/10">
        <FileSpreadsheet className="size-5" />
        {fisier?.name ?? "Alege fișierul Excel (.xlsx)"}
        <input
          type="file"
          accept=".xlsx"
          className="hidden"
          onChange={(e) => {
            setFisier(e.target.files?.[0] ?? null);
            reseteaza();
          }}
        />
      </label>

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1.5">
          <span className="font-medium">Foaia</span>
          <select
            className={selectClass}
            value={foaie}
            onChange={(e) => {
              setFoaie(e.target.value);
              setReguli(e.target.value === "Demo 10 copii");
              reseteaza();
            }}
          >
            <option>Demo 10 copii</option>
            <option>Orar general</option>
          </select>
        </div>
        <div className="space-y-1.5">
          <span className="font-medium">Cum se pune în calendar</span>
          <select className={selectClass} value={mod} onChange={(e) => { setMod(e.target.value as Mod); reseteaza(); }}>
            <option value="luna">Toată luna (aceeași săptămână se repetă)</option>
            <option value="saptamani">Doar o săptămână</option>
            <option value="zi">O singură zi din Excel, pe o dată aleasă (demo)</option>
          </select>
        </div>
        {mod === "zi" ? (
          <>
            <div className="space-y-1.5">
              <span className="font-medium">Ziua din Excel</span>
              <select className={selectClass} value={ziExcel} onChange={(e) => { setZiExcel(Number(e.target.value)); reseteaza(); }}>
                {ZILE.slice(0, 5).map((z, i) => (
                  <option key={z} value={i}>
                    {z}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <span className="font-medium">Pe data</span>
              <Input type="date" value={dataTinta} onChange={(e) => { setDataTinta(e.target.value); reseteaza(); }} />
            </div>
          </>
        ) : (
          <div className="space-y-1.5">
            <span className="font-medium">{mod === "luna" ? "Începând cu săptămâna din" : "Săptămâna din"}</span>
            <Input type="date" value={saptamana} onChange={(e) => { setSaptamana(e.target.value); reseteaza(); }} />
          </div>
        )}
      </div>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={reguli} onChange={(e) => { setReguli(e.target.checked); reseteaza(); }} className="size-4 accent-[#2F7FC1]" />
        Aplică regulile din foaia „Reguli demo” (norme, relații copil–terapeut, disponibilitate, grupuri)
      </label>

      {eroare && <p className="text-rose-700">{eroare}</p>}

      {r && (
        <div className="max-h-[45vh] space-y-3 overflow-y-auto rounded-lg border bg-slate-50 p-3">
          <p>
            {r.dates.length ? `${dataScurta(r.dates[0])} – ${dataScurta(r.dates[r.dates.length - 1])} (${r.dates.length} zile)` : "Nicio zi viitoare în interval"}
            : <b>{r.appointments_created} programări noi</b>, {r.duplicates_skipped} existau deja,{" "}
            <b className={r.conflicts_skipped ? "text-rose-700" : ""}>{r.conflicts_skipped} imposibil de plasat</b>, {r.blocks_imported}{" "}
            intervale blocate (celule roșii).
          </p>
          {r.accounts.length > 0 && (
            <div>
              <p className="font-medium">Conturi noi de terapeut (parola {r.accounts[0].password}):</p>
              <ul className="list-inside list-disc">
                {r.accounts.map((a) => (
                  <li key={a.email}>
                    {a.name}: <code>{a.email}</code>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {r.children_created.length > 0 && <p>Copii noi: {r.children_created.join(", ")}</p>}
          {r.rules_applied && <p>Reguli demo aplicate{r.groups_created.length ? `; grupuri create: ${r.groups_created.join(", ")}` : ""}.</p>}
          {r.impossible.length > 0 && (
            <div>
              <p className="font-medium text-rose-700">Ședințe imposibil de plasat (rămân vizibile aici):</p>
              <ul className="space-y-1">
                {r.impossible.map((i, k) => (
                  <li key={k}>
                    <b>
                      {i.when} · {i.therapist} cu {i.children.join(" + ")}
                    </b>{" "}
                    <span className="text-muted-foreground">({i.source})</span>: {i.reasons.join("; ")}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {r.warnings.length > 0 && (
            <details>
              <summary className="cursor-pointer font-medium">Necesită clarificare / avertismente ({r.warnings.length})</summary>
              <ul className="mt-1 list-inside list-disc text-muted-foreground">
                {r.warnings.map((w, k) => (
                  <li key={k}>{w}</li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}

      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onRenunta}>
          Renunță
        </Button>
        <Button disabled={!fisier || lucrez || (r !== null && r.appointments_created === 0 && r.blocks_imported === 0)} onClick={() => trimite(!r)}>
          {lucrez ? "Se lucrează…" : r ? `Importă ${r.appointments_created} programări` : "Verifică fișierul"}
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        Previzualizarea nu salvează nimic. Celulele roșii rămân blocate; notațiile cu „?” și blocajele fără oră sunt semnalate pentru
        clarificare.
      </p>
    </div>
  );
}
