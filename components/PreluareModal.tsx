"use client";

import { useState, type ReactNode } from "react";
import { Clock, TriangleAlert } from "lucide-react";
import { ora } from "@/lib/format";

export type SedintaDeschisa = {
  session_id: number;
  child: string;
  therapist: string;
  same_therapist: boolean;
  start_real: string;
};

const motive = ["A uitat să oprească", "Start din greșeală", "Altul"];

// Fereastră de jos (pe telefon) / centrată (pe calculator)
export function Sheet({ children, label }: { children: ReactNode; label: string }) {
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/50 lg:items-center">
      <div
        role="dialog"
        aria-modal="true"
        aria-label={label}
        className="max-h-[92vh] w-full max-w-md overflow-y-auto rounded-t-3xl border-t-4 border-[#F7931E] bg-white px-5 pb-6 pt-3 text-slate-900 shadow-2xl lg:rounded-3xl"
      >
        <div className="mx-auto mb-4 h-1.5 w-12 rounded-full bg-slate-200 lg:hidden" />
        {children}
      </div>
    </div>
  );
}

export function PreluareModal({
  open,
  acum,
  onCancel,
  onConfirm,
}: {
  open: SedintaDeschisa[];
  acum: string;
  onCancel: () => void;
  onConfirm: (motiv: string) => void;
}) {
  const [confirmat, setConfirmat] = useState(false);
  const [motiv, setMotiv] = useState("");
  const [detalii, setDetalii] = useState("");
  const [trimit, setTrimit] = useState(false);
  const motivFinal = motiv === "Altul" ? detalii.trim() : motiv;

  return (
    <Sheet label="Ședința anterioară este încă deschisă">
      <div className="flex items-start gap-3">
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-orange-50 text-orange-600">
          <TriangleAlert className="h-5 w-5" />
        </span>
        <h2 className="pt-1 text-xl font-bold leading-snug">Ședința anterioară este încă deschisă</h2>
      </div>

      {open.map((o) => (
        <p key={o.session_id} className="mt-3 text-[15px] text-slate-600">
          {o.child} are o ședință pornită la <strong className="text-slate-900">{ora(o.start_real)}</strong>{" "}
          {o.same_therapist ? "chiar de tine" : <>de <strong className="text-slate-900">{o.therapist}</strong></>}, care nu a
          fost oprită.
        </p>
      ))}

      <p className="mt-3 rounded-xl bg-slate-100 p-3 text-sm text-slate-600">
        Dacă ai preluat copilul, ședința veche se închide acum ({acum}), a ta pornește, iar coordonatorul primește cazul
        spre aprobare. Ora înregistrată rămâne vizibilă chiar dacă se corectează ulterior.
      </p>

      <label
        className={`mt-4 flex cursor-pointer items-center gap-3 rounded-xl border-2 p-4 font-semibold transition ${
          confirmat ? "border-[#1B8BC4] bg-sky-50" : "border-slate-200"
        }`}
      >
        <input
          type="checkbox"
          checked={confirmat}
          onChange={(e) => setConfirmat(e.target.checked)}
          className="h-5 w-5 accent-[#1B8BC4]"
        />
        Confirm că am preluat copilul
      </label>

      <p className="mt-5 text-xs font-bold uppercase tracking-[0.14em] text-slate-500">Motiv *</p>
      <div className="mt-2 flex flex-wrap gap-2">
        {motive.map((m) => (
          <button
            key={m}
            type="button"
            aria-pressed={motiv === m}
            onClick={() => setMotiv(m)}
            className={`rounded-full border-2 px-4 py-2.5 text-sm font-semibold transition ${
              motiv === m ? "border-[#1B8BC4] bg-sky-50 text-[#1677A8]" : "border-slate-200 text-slate-800 hover:border-slate-300"
            }`}
          >
            {m}
          </button>
        ))}
      </div>

      {motiv === "Altul" && (
        <textarea
          value={detalii}
          onChange={(e) => setDetalii(e.target.value)}
          placeholder="Scrie motivul"
          rows={3}
          className="mt-3 w-full rounded-xl border border-slate-300 p-3 text-base"
        />
      )}

      <div className="mt-6 flex gap-3">
        <button
          type="button"
          onClick={onCancel}
          className="rounded-xl border border-slate-300 px-5 py-4 font-semibold hover:bg-slate-50"
        >
          Renunță
        </button>
        <button
          type="button"
          disabled={!confirmat || !motivFinal || trimit}
          onClick={() => {
            setTrimit(true);
            onConfirm(motivFinal);
          }}
          className="flex-1 rounded-xl bg-[#1B8BC4] py-4 text-sm font-bold uppercase tracking-[0.12em] text-white shadow-lg shadow-sky-700/20 transition hover:bg-[#1677A8] disabled:opacity-40"
        >
          Confirmă preluarea
        </button>
      </div>
    </Sheet>
  );
}

export function ConfirmareOra({
  mesaj,
  onCancel,
  onConfirm,
}: {
  mesaj: string;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  return (
    <Sheet label="Pornire în afara orarului">
      <div className="flex items-start gap-3">
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-orange-50 text-orange-600">
          <Clock className="h-5 w-5" />
        </span>
        <h2 className="pt-1 text-xl font-bold leading-snug">Pornești în afara orarului?</h2>
      </div>
      <p className="mt-3 text-[15px] text-slate-600">{mesaj}</p>
      <div className="mt-6 flex gap-3">
        <button type="button" onClick={onCancel} className="rounded-xl border border-slate-300 px-5 py-4 font-semibold hover:bg-slate-50">
          Renunță
        </button>
        <button
          type="button"
          onClick={onConfirm}
          className="flex-1 rounded-xl bg-[#1B8BC4] py-4 text-sm font-bold uppercase tracking-[0.12em] text-white hover:bg-[#1677A8]"
        >
          Pornește oricum
        </button>
      </div>
    </Sheet>
  );
}
