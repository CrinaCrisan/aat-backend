"use client";
// Datele live pentru coordonator și conducere: /live, programul de azi și cazurile de aprobat.
// Se actualizează imediat prin WebSocket (după orice modificare) și, ca rezervă, la 15 secunde.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, apiUrl } from "@/lib/api";
import { useUser } from "@/lib/auth";
import { syncServerTime } from "@/lib/clock";
import type { ExceptieApi, LiveApi, OrarApi, ProgramareApi } from "@/lib/types";

export function useDateReale() {
  const token = useUser().user?.token;
  const [live, setLive] = useState<LiveApi | null>(null);
  const [programAzi, setProgramAzi] = useState<ProgramareApi[]>([]);
  const [exceptii, setExceptii] = useState<ExceptieApi[]>([]);
  const [conectat, setConectat] = useState(false);
  const [incarcat, setIncarcat] = useState(false);
  const inCurs = useRef(false);

  const reincarca = useCallback(async () => {
    if (!token || inCurs.current) return;
    inCurs.current = true;
    try {
      const [l, s, e] = await Promise.all([
        api<LiveApi>("/live", {}, token),
        api<OrarApi>("/schedule", {}, token),
        api<ExceptieApi[]>("/exceptions", {}, token),
      ]);
      syncServerTime(l.server_time);
      setLive(l);
      setProgramAzi(s.items);
      setExceptii(e);
      setIncarcat(true);
    } catch {
      // păstrăm ultimele date; reîncercăm la următorul pas
    } finally {
      inCurs.current = false;
    }
  }, [token]);

  useEffect(() => {
    if (!token) return;
    let ws: WebSocket | null = null;
    let inchis = false;
    let reconectare: ReturnType<typeof setTimeout> | undefined;
    let ping: ReturnType<typeof setInterval> | undefined;

    const conecteaza = () => {
      if (inchis) return;
      try {
        ws = new WebSocket(`${apiUrl().replace(/^http/, "ws")}/ws/live?token=${encodeURIComponent(token)}`);
      } catch {
        reconectare = setTimeout(conecteaza, 5000);
        return;
      }
      ws.onopen = () => {
        setConectat(true);
        reincarca();
        ping = setInterval(() => ws?.readyState === WebSocket.OPEN && ws.send("ping"), 25000);
      };
      ws.onmessage = () => reincarca();
      ws.onclose = () => {
        setConectat(false);
        clearInterval(ping);
        if (!inchis) reconectare = setTimeout(conecteaza, 3000);
      };
    };

    const prima = setTimeout(() => {
      reincarca();
      conecteaza();
    }, 0);
    const id = setInterval(reincarca, 15000);
    const vizibil = () => document.visibilityState === "visible" && reincarca();
    document.addEventListener("visibilitychange", vizibil);
    return () => {
      inchis = true;
      clearTimeout(prima);
      clearTimeout(reconectare);
      clearInterval(id);
      clearInterval(ping);
      document.removeEventListener("visibilitychange", vizibil);
      ws?.close();
    };
  }, [token, reincarca]);

  return { live, programAzi, exceptii, nrExceptiiInAsteptare: exceptii.length, token, reincarca, conectat, incarcat };
}
