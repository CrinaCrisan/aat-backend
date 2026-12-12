"use client";
import { useEffect, useState } from "react";

// Ceasul serverului: telefonul poate avea ora greșită, cronometrul nu.
let offset = 0;

export function syncServerTime(iso?: string | null) {
  if (!iso) return;
  const server = Date.parse(iso);
  if (!Number.isNaN(server)) offset = server - Date.now();
}

export function serverNow() {
  return Date.now() + offset;
}

// Ora curentă (după server), actualizată la fiecare secundă; null până la montare
export function useServerNow(active = true) {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    if (!active) return;
    const tick = () => setNow(serverNow());
    const first = setTimeout(tick, 0);
    const id = setInterval(tick, 1000);
    return () => {
      clearTimeout(first);
      clearInterval(id);
    };
  }, [active]);
  return now;
}
