// Afișare de ore și date, mereu în ora României
const TZ = "Europe/Bucharest";

export const ZILE = ["luni", "marți", "miercuri", "joi", "vineri", "sâmbătă", "duminică"];

export function ora(v?: string | Date | null) {
  if (!v) return "–";
  return new Date(v).toLocaleTimeString("ro-RO", { hour: "2-digit", minute: "2-digit", timeZone: TZ });
}

export function interval(a?: string | null, b?: string | null) {
  return `${ora(a)}–${ora(b)}`;
}

export function dataLunga(v: string | Date) {
  const d = typeof v === "string" && v.length === 10 ? new Date(`${v}T12:00:00`) : new Date(v);
  return d.toLocaleDateString("ro-RO", { weekday: "long", day: "numeric", month: "long", timeZone: TZ });
}

export function dataScurta(v: string | Date) {
  const d = typeof v === "string" && v.length === 10 ? new Date(`${v}T12:00:00`) : new Date(v);
  return d.toLocaleDateString("ro-RO", { day: "numeric", month: "short", year: "numeric", timeZone: TZ });
}

// AAAA-LL-ZZ în ora României (pentru <input type="date"> și parametri API)
export function ziIso(v: string | Date = new Date()) {
  return new Date(v).toLocaleDateString("sv-SE", { timeZone: TZ });
}

// HH:MM în ora României (pentru <input type="time">)
export function oraIso(v: string | Date) {
  return new Date(v).toLocaleTimeString("sv-SE", { hour: "2-digit", minute: "2-digit", timeZone: TZ });
}

export function mutaZi(zi: string, zile: number) {
  const [a, l, z] = zi.split("-").map(Number);
  const d = new Date(Date.UTC(a, l - 1, z + zile));
  return d.toISOString().slice(0, 10);
}

export function ziDinSaptamana(zi: string) {
  const [a, l, z] = zi.split("-").map(Number);
  return (new Date(Date.UTC(a, l - 1, z)).getUTCDay() + 6) % 7; // 0 = luni
}

// Cronometru: „10 min : 23 sec”
export function cronometru(sec: number) {
  const s = Math.max(0, Math.floor(sec));
  return `${Math.floor(s / 60)} min : ${String(s % 60).padStart(2, "0")} sec`;
}

export function ore(min: number) {
  return `${(min / 60).toFixed(1).replace(".", ",")} h`;
}

// Data + ora locală → string fără fus orar (backend-ul o tratează ca ora României)
export function laData(zi: string, hhmm: string) {
  return `${zi}T${hhmm}:00`;
}
