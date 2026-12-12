"use client";

import Image from "next/image";
import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { ApiError, api, errorMessage, post } from "@/lib/api";
import { serverNow, syncServerTime, useServerNow } from "@/lib/clock";
import { cronometru, dataLunga, interval, ora, ziIso } from "@/lib/format";
import { logout, useRequireRole } from "@/lib/auth";
import type { OrarApi, ProgramareApi, SedintaApi } from "@/lib/types";
import { ConfirmareOra, PreluareModal, type SedintaDeschisa } from "@/components/PreluareModal";

type Stare = "programat" | "activ" | "incheiat";

// Un card = o ședință (individuală) sau toți copiii unui grup, la aceeași oră
type Card = {
  key: string;
  items: ProgramareApi[];
  start: string;
  end: string;
  minute: number;
  nume: string;
  stare: Stare;
  sedinta: SedintaApi | null;
  deSosit: ProgramareApi[];
  dePredat: ProgramareApi[];
};

const btn = "w-full rounded-xl py-4 text-sm font-bold uppercase tracking-[0.12em] transition active:scale-[0.98] disabled:opacity-50";

function carduri(items: ProgramareApi[]): Card[] {
  const map = new Map<string, ProgramareApi[]>();
  for (const i of items) {
    const key = i.is_group ? `g${i.group_id}-${i.start_planned}` : `a${i.id}`;
    map.set(key, [...(map.get(key) ?? []), i]);
  }
  return [...map.entries()].map(([key, lst]) => {
    const sesiuni = lst.map((i) => i.session).filter((s): s is SedintaApi => !!s && s.status !== "ANULATA");
    const activa = sesiuni.find((s) => s.status === "ACTIVA");
    const incheiat = !activa && sesiuni.length > 0 && sesiuni.length === lst.length;
    return {
      key,
      items: lst,
      start: lst[0].start_planned,
      end: lst[0].end_planned,
      minute: lst[0].planned_minutes,
      nume: lst.map((i) => i.child_name).join(" + "),
      stare: activa ? "activ" : incheiat ? "incheiat" : "programat",
      sedinta: activa ?? sesiuni[0] ?? null,
      deSosit: lst.filter((i) => i.is_first_of_day && !i.child_arrived_at),
      dePredat: lst.filter((i) => i.is_last_of_day && !i.child_handed_over_at),
    };
  });
}

function CardActiv({ c, onStop, ocupat }: { c: Card; onStop: () => void; ocupat: boolean }) {
  const now = useServerNow();
  const start = c.sedinta?.start_real ? Date.parse(c.sedinta.start_real) : null;
  const sec = now !== null && start !== null ? (now - start) / 1000 : 0;
  const procent = Math.min(100, (sec / (c.minute * 60)) * 100);
  const peste = Math.floor(sec / 60) - c.minute;
  const preluare = c.items.find((i) => i.takeover)?.takeover;

  return (
    <article className="rounded-2xl bg-[#0F172A] p-5 text-white shadow-xl shadow-slate-900/25">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm text-slate-300">Programat {interval(c.start, c.end)}</p>
          <h3 className="text-lg font-bold">{c.nume}</h3>
          {c.items.length > 1 && (
            <p className="text-sm text-slate-400">
              Grup · {c.items.length} ședințe (câte una pe copil) · o singură oră de activitate
            </p>
          )}
        </div>
        <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-emerald-500/15 px-2.5 py-1 text-xs font-semibold text-emerald-400">
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
          În ședință
        </span>
      </div>

      <p className="mt-5 text-center text-4xl font-extrabold tabular-nums tracking-tight sm:text-5xl" aria-live="off">
        {now === null ? "—" : cronometru(sec)}
      </p>
      <p className="mt-1 text-center text-sm text-slate-400">
        început la {ora(c.sedinta?.start_real)} · planificat {c.minute} min
        {peste > 0 && <span className="text-[#F7931E]"> · +{peste} min peste</span>}
      </p>
      {c.sedinta?.pending_review.length ? (
        <p className="mt-2 text-center text-xs text-amber-300">De verificat de coordonator: {c.sedinta.pending_review.join(", ")}</p>
      ) : null}
      {preluare && (
        <p className="mt-2 rounded-lg bg-white/10 p-2 text-center text-xs text-slate-200">
          Preluat de la {preluare.closed_session_therapist} (ședința pornită la {ora(preluare.closed_session_start)} a fost închisă la{" "}
          {ora(preluare.closed_at)}) · {preluare.status === "IN_ASTEPTARE" ? "trimis spre aprobare" : preluare.status === "APROBAT" ? "aprobat" : "respins"}
        </p>
      )}

      <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-slate-700">
        <div className="h-full rounded-full bg-[#F7931E] transition-all" style={{ width: `${procent}%` }} />
      </div>

      <button onClick={onStop} disabled={ocupat} className={`${btn} mt-5 bg-red-500 text-white hover:bg-red-600`}>
        Stop ședință
      </button>
    </article>
  );
}

function CardSedinta({
  c,
  altaActiva,
  ocupat,
  onStart,
  onSosit,
  onPredat,
}: {
  c: Card;
  altaActiva: boolean;
  ocupat: boolean;
  onStart: () => void;
  onSosit: () => void;
  onPredat: () => void;
}) {
  const s = c.sedinta;
  const sosire = c.items.find((i) => i.is_first_of_day && i.child_arrived_at);
  const predare = c.items.find((i) => i.is_last_of_day && i.child_handed_over_at);
  const preluare = c.items.find((i) => i.takeover)?.takeover;
  const respinsa = c.items.find((i) => i.session?.status === "ANULATA");
  const eticheta =
    c.stare === "incheiat"
      ? s?.status === "NECESITA_VERIFICARE"
        ? { t: "De verificat", cls: "bg-amber-50 text-amber-800" }
        : { t: "Finalizată", cls: "bg-emerald-50 text-emerald-700" }
      : c.items.length > 1
        ? { t: "Grup", cls: "bg-sky-50 text-sky-700" }
        : { t: "Programată", cls: "bg-slate-100 text-slate-600" };

  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm text-slate-500">{interval(c.start, c.end)}</p>
          <h3 className="text-lg font-bold text-slate-900">{c.nume}</h3>
        </div>
        <span className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold ${eticheta.cls}`}>{eticheta.t}</span>
      </div>

      <div className="mt-1 space-y-0.5 text-sm text-slate-600">
        {c.items.length > 1 && <p>{c.items.length} ședințe (câte una pe copil) · o singură oră de activitate</p>}
        {c.stare === "programat" && c.deSosit.length > 0 && <p>Prima ședință a zilei: marchează întâi „Copil sosit”.</p>}
        {c.stare === "programat" && c.items.some((i) => i.is_last_of_day) && <p>Ultima ședință a zilei: la final marchezi „Copil predat”.</p>}
        {sosire && (
          <p>
            Sosit la {ora(sosire.child_arrived_at)}
            {(sosire.child_arrival_delay_minutes ?? 0) > 0 && (
              <span className="font-semibold text-orange-600"> · întârziere {sosire.child_arrival_delay_minutes} min</span>
            )}
          </p>
        )}
        {c.stare === "incheiat" && s && (
          <p>
            {ora(s.start_real)}–{ora(s.end_real)} · Planificat {c.minute} min · Real{" "}
            <span className="font-semibold text-[#1B8BC4]">{s.real_minutes} min</span>
          </p>
        )}
        {s?.corrected && (
          <p className="text-xs text-slate-500">
            Corectat de coordonator (înregistrat {ora(s.start_real_recorded ?? s.start_real)}–{ora(s.end_real_recorded ?? s.end_real)})
          </p>
        )}
        {c.items[0].status_reason && c.stare === "programat" && (
          <p className="text-xs text-slate-500">Notă coordonator: {c.items[0].status_reason}</p>
        )}
      </div>

      {preluare && (
        <p className="mt-3 rounded-lg bg-orange-50 p-2.5 text-sm text-orange-900">
          Ai preluat copilul de la {preluare.closed_session_therapist} (pornită la {ora(preluare.closed_session_start)}, închisă la{" "}
          {ora(preluare.closed_at)}). Motiv: {preluare.reason} ·{" "}
          {preluare.status === "IN_ASTEPTARE" ? "trimisă spre aprobare" : preluare.status === "APROBAT" ? "aprobată" : "respinsă"}
        </p>
      )}
      {s && s.pending_review.length > 0 && c.stare === "incheiat" && (
        <p className="mt-3 rounded-lg bg-amber-50 p-2.5 text-sm text-amber-800">
          Semnalată coordonatorului: {s.pending_review.join(", ")}.
        </p>
      )}
      {respinsa && c.stare === "programat" && (
        <p className="mt-3 rounded-lg bg-red-50 p-2.5 text-sm text-red-800">Ședința anterioară a fost respinsă de coordonator.</p>
      )}

      {c.stare === "programat" && (
        <div className="mt-4">
          {c.deSosit.length > 0 ? (
            <button className={`${btn} bg-[#0F172A] text-white hover:bg-slate-800`} disabled={ocupat} onClick={onSosit}>
              Copil sosit
            </button>
          ) : (
            <>
              <button
                disabled={altaActiva || ocupat}
                onClick={onStart}
                className={`${btn} ${
                  altaActiva
                    ? "cursor-not-allowed bg-slate-200 text-slate-400"
                    : "bg-[#1B8BC4] text-white shadow-lg shadow-sky-700/20 hover:bg-[#1677A8]"
                }`}
              >
                Start ședință
              </button>
              {altaActiva && <p className="mt-2 text-center text-xs text-slate-500">Oprește întâi ședința activă</p>}
            </>
          )}
        </div>
      )}

      {c.stare === "incheiat" &&
        (predare ? (
          <p className="mt-3 text-sm text-slate-600">
            Predat părintelui la {ora(predare.child_handed_over_at)}
            {(predare.parent_delay_minutes ?? 0) > 0 && (
              <span className="font-semibold text-orange-600"> · părinte întârziat {predare.parent_delay_minutes} min</span>
            )}
          </p>
        ) : (
          c.dePredat.length > 0 && (
            <button className={`${btn} mt-4 bg-[#0F172A] text-white hover:bg-slate-800`} disabled={ocupat} onClick={onPredat}>
              Copil predat
            </button>
          )
        ))}
    </article>
  );
}

export default function TerapeutPage() {
  const { user, allowed } = useRequireRole("terapeut");
  const token = user?.token;
  const [tab, setTab] = useState<"azi" | "viitoare">("azi");
  const [items, setItems] = useState<ProgramareApi[]>([]);
  const [incarcat, setIncarcat] = useState(false);
  const [ocupat, setOcupat] = useState(false);
  const [preluare, setPreluare] = useState<{ card: Card; open: SedintaDeschisa[]; outside: boolean } | null>(null);
  const [confirmOra, setConfirmOra] = useState<{ card: Card; mesaj: string } | null>(null);

  const incarca = useCallback(async () => {
    if (!token) return;
    try {
      const r = await api<OrarApi>("/schedule/me", {}, token);
      syncServerTime(r.server_time);
      setItems(r.items);
      setIncarcat(true);
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) toast.error(errorMessage(e), { id: "incarcare" });
    }
  }, [token]);

  useEffect(() => {
    const prima = setTimeout(incarca, 0);
    const id = setInterval(incarca, 15000);
    const vizibil = () => document.visibilityState === "visible" && incarca();
    document.addEventListener("visibilitychange", vizibil);
    return () => {
      clearTimeout(prima);
      clearInterval(id);
      document.removeEventListener("visibilitychange", vizibil);
    };
  }, [incarca]);

  const azi = ziIso(new Date(serverNow()));
  const deAzi = useMemo(() => carduri(items.filter((i) => ziIso(i.start_planned) === azi)), [items, azi]);
  const viitoare = useMemo(() => {
    const zile = new Map<string, Card[]>();
    for (const c of carduri(items.filter((i) => ziIso(i.start_planned) > azi))) {
      const z = ziIso(c.start);
      zile.set(z, [...(zile.get(z) ?? []), c]);
    }
    return [...zile.entries()];
  }, [items, azi]);
  const activa = deAzi.some((c) => c.stare === "activ");

  async function actiune(fn: () => Promise<unknown>, succes?: string) {
    setOcupat(true);
    try {
      await fn();
      if (succes) toast.success(succes);
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setOcupat(false);
      await incarca();
    }
  }

  async function porneste(card: Card, extra: { takeover?: boolean; reason?: string; confirm_outside_schedule?: boolean } = {}) {
    setOcupat(true);
    try {
      await post("/sessions/start", { appointment_id: card.items[0].id, ...extra }, token);
      setPreluare(null);
      setConfirmOra(null);
    } catch (e) {
      if (e instanceof ApiError && e.code === "IN_AFARA_ORARULUI") {
        setConfirmOra({ card, mesaj: e.message });
      } else if (e instanceof ApiError && e.code === "SEDINTA_DESCHISA") {
        const d = e.detail as { open?: SedintaDeschisa[] };
        setConfirmOra(null);
        setPreluare({ card, open: d.open ?? [], outside: !!extra.confirm_outside_schedule });
      } else {
        setPreluare(null);
        toast.error(errorMessage(e));
      }
    } finally {
      setOcupat(false);
      await incarca();
    }
  }

  const sosit = (c: Card) =>
    actiune(async () => {
      for (const i of c.deSosit) {
        await post(`/children/${i.child_id}/arrived`, {}, token).catch((e) => {
          if (!(e instanceof ApiError && e.status === 409)) throw e;
        });
      }
    });

  const predat = (c: Card) =>
    actiune(async () => {
      for (const i of c.dePredat) {
        await post(`/children/${i.child_id}/handed-over`, {}, token).catch((e) => {
          if (!(e instanceof ApiError && e.status === 409 && e.message.startsWith("Deja"))) throw e;
        });
      }
    });

  const stop = (c: Card) => actiune(() => post(`/sessions/${c.sedinta!.id}/stop`, {}, token));

  if (!allowed) return null;

  const initiale = (user?.name ?? "")
    .split(/\s+/)
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
  const tabBtn = (activ: boolean) =>
    `flex-1 rounded-lg py-2.5 text-sm font-semibold transition ${activ ? "bg-white text-slate-900" : "text-white hover:bg-white/10"}`;

  return (
    <div className="min-h-screen bg-slate-100">
      <header className="bg-[#0F172A] px-5 pb-6 pt-5 text-white">
        <div className="mx-auto max-w-md lg:max-w-5xl">
          <div className="flex items-center justify-between">
            <Image src="/logo.png" alt="Autism Transilvania" width={308} height={164} className="h-11 w-auto" />
            <div className="flex items-center gap-2">
              <span className="flex h-9 w-9 items-center justify-center rounded-full bg-[#F7931E] text-sm font-bold text-[#0F172A]">
                {initiale}
              </span>
              <button onClick={logout} className="rounded-lg border border-slate-600 px-3 py-1.5 text-sm font-semibold hover:bg-slate-800">
                Ieși
              </button>
            </div>
          </div>

          <span className="mt-6 inline-block rounded border border-[#F7931E] px-2.5 py-1 text-xs font-bold uppercase tracking-[0.14em] text-[#F7931E]">
            {dataLunga(azi)}
          </span>
          <h1 className="mt-3 text-3xl font-extrabold">
            Programul <span className="text-[#F7931E]">meu</span>
          </h1>
          <p className="mt-1 text-sm text-slate-300">
            {user?.name} · {deAzi.reduce((n, c) => n + c.items.length, 0)} ședințe azi
          </p>

          <div className="mt-5 flex gap-1 rounded-xl bg-slate-800 p-1 lg:max-w-xs">
            <button className={tabBtn(tab === "azi")} onClick={() => setTab("azi")}>
              Azi
            </button>
            <button className={tabBtn(tab === "viitoare")} onClick={() => setTab("viitoare")}>
              Viitoare
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-md px-4 py-5 lg:max-w-5xl">
        {tab === "azi" &&
          (deAzi.length === 0 ? (
            <p className="rounded-2xl bg-white p-6 text-center text-slate-500">
              {incarcat ? "Nu ai ședințe programate azi." : "Se încarcă programul…"}
            </p>
          ) : (
            <div className="grid gap-3 lg:grid-cols-2 lg:gap-4">
              {deAzi.map((c) =>
                c.stare === "activ" ? (
                  <CardActiv key={c.key} c={c} ocupat={ocupat} onStop={() => stop(c)} />
                ) : (
                  <CardSedinta
                    key={c.key}
                    c={c}
                    altaActiva={activa}
                    ocupat={ocupat}
                    onStart={() => porneste(c)}
                    onSosit={() => sosit(c)}
                    onPredat={() => predat(c)}
                  />
                )
              )}
            </div>
          ))}

        {tab === "viitoare" &&
          (viitoare.length === 0 ? (
            <p className="rounded-2xl bg-white p-6 text-center text-slate-500">Nicio programare în următoarele două săptămâni.</p>
          ) : (
            <div className="space-y-6">
              {viitoare.map(([zi, lst]) => (
                <section key={zi}>
                  <h2 className="mb-2 text-xs font-bold uppercase tracking-[0.14em] text-slate-500">{dataLunga(zi)}</h2>
                  <div className="grid gap-3 lg:grid-cols-2">
                    {lst.map((c) => (
                      <article key={c.key} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                        <p className="text-sm text-slate-500">
                          {interval(c.start, c.end)} · {c.minute} min
                        </p>
                        <h3 className="text-lg font-bold text-slate-900">{c.nume}</h3>
                        {c.items.length > 1 && <p className="text-sm text-slate-500">Grup · {c.items.length} copii</p>}
                      </article>
                    ))}
                  </div>
                </section>
              ))}
            </div>
          ))}
      </main>

      {confirmOra && (
        <ConfirmareOra
          mesaj={confirmOra.mesaj}
          onCancel={() => setConfirmOra(null)}
          onConfirm={() => porneste(confirmOra.card, { confirm_outside_schedule: true })}
        />
      )}
      {preluare && (
        <PreluareModal
          open={preluare.open}
          acum={ora(new Date(serverNow()))}
          onCancel={() => setPreluare(null)}
          onConfirm={(motiv) =>
            porneste(preluare.card, { takeover: true, reason: motiv, confirm_outside_schedule: preluare.outside })
          }
        />
      )}
    </div>
  );
}
