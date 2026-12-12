import type { ProgramareApi } from "@/lib/types";

export type StatusProgramare = "programata" | "activa" | "finalizata" | "de_verificat" | "anulata" | "absent";

export function statusProgramare(p: ProgramareApi): StatusProgramare {
  if (p.session?.status === "ACTIVA") return "activa";
  if (p.status === "ANULAT_FAMILIE" || p.status === "ANULAT_ASOCIATIE") return "anulata";
  if (p.status === "ABSENT") return "absent";
  if (p.status === "EFECTUAT") return p.session?.status === "NECESITA_VERIFICARE" ? "de_verificat" : "finalizata";
  return "programata";
}

export const etichetaStatus: Record<StatusProgramare, string> = {
  programata: "Programată",
  activa: "● Activă",
  finalizata: "Finalizată",
  de_verificat: "Finalizată · de verificat",
  anulata: "Anulată",
  absent: "Absent",
};

export const chipStatus: Record<StatusProgramare, string> = {
  programata: "bg-slate-100 text-slate-700",
  activa: "bg-sky-50 text-[#22679F]",
  finalizata: "bg-emerald-50 text-emerald-700",
  de_verificat: "bg-amber-50 text-amber-800",
  anulata: "bg-red-50 text-red-700",
  absent: "bg-red-50 text-red-700",
};

export function motivAnulare(p: ProgramareApi) {
  if (p.status === "ANULAT_FAMILIE") return "Anulat de familie";
  if (p.status === "ANULAT_ASOCIATIE") return "Anulat de asociație";
  return null;
}
