"use client";

import Image from "next/image";
import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { CircleCheck, Eye, EyeOff, Info, Lock, Mail, ShieldCheck } from "lucide-react";
import { ApiError } from "@/lib/api";
import { login, homeFor, roleLabel, useUser, DEMO_USERS } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const { user, ready } = useUser();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");

  // Dacă e deja logat, îl trimitem direct la pagina lui
  useEffect(() => {
    if (ready && user) router.replace(homeFor[user.role]);
  }, [ready, user, router]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    if (!email || !password) {
      setError("Completează emailul și parola.");
      return;
    }
    let u;
    try {
      u = await login(email, password);
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 401
          ? "Email sau parolă greșită."
          : "Nu mă pot conecta la server."
      );
      return;
    }
    router.replace(homeFor[u.role]);
  }

  return (
    <main className="relative min-h-screen overflow-hidden bg-slate-950 text-white">
      {/* Fundal: imaginea + strat întunecat */}
      <Image
        src="/aat.jpeg"
        alt=""
        fill
        priority
        className="scale-110 object-cover opacity-60 blur-[2px]"
      />
      <div className="absolute inset-0 bg-gradient-to-r from-slate-950/95 via-slate-900/80 to-slate-900/50" />

      <div className="relative mx-auto grid min-h-screen max-w-6xl items-center gap-10 px-6 py-12 lg:grid-cols-2 lg:px-10">
        {/* Stânga: text */}
        <section>
          <span className="inline-block rounded border border-[#F7931E] px-3 py-1 text-xs font-bold uppercase tracking-widest text-[#F7931E]">
            Asociația Autism Transilvania
          </span>

          <h1 className="mt-6 text-3xl font-extrabold leading-tight sm:text-4xl lg:text-5xl">
            Urmărește ședințele de terapie{" "}
            <span className="text-[#F7931E]">în timp real</span>, de pe telefon sau calculator.
          </h1>

          <p className="mt-5 max-w-md text-slate-300">
            Terapeuții își înregistrează ședințele, coordonatorii văd totul live, iar conducerea
            primește rapoarte exacte.
          </p>

          <div className="mt-6 flex flex-wrap gap-x-5 gap-y-2 text-sm text-slate-300">
            <span className="flex items-center gap-1.5">
              <CircleCheck className="h-4 w-4" /> Acces pe roluri
            </span>
            <span className="flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4" /> Istoric complet al modificărilor
            </span>
          </div>
        </section>

        {/* Dreapta: cardul de login */}
        <section className="w-full lg:justify-self-end">
          <div className="mx-auto w-full max-w-sm overflow-hidden rounded-2xl bg-white text-slate-900 shadow-2xl">
            <div className="h-1.5 bg-[#F7931E]" />

            <div className="p-8">
              <Image
                src="/aat.jpeg"
                alt="Autism Transilvania"
                width={300}
                height={150}
                className="mx-auto h-auto w-44"
              />

              <h2 className="mt-4 text-center text-xl font-bold">Intră în cont</h2>
              <p className="mt-1 text-center text-sm text-slate-500">
                Folosește emailul primit de la asociație
              </p>

              <form onSubmit={handleSubmit} className="mt-6 space-y-4">
                <label className="flex items-center gap-3 rounded-lg border border-slate-300 px-3 focus-within:border-[#1B8BC4] focus-within:ring-2 focus-within:ring-[#1B8BC4]/20">
                  <Mail className="h-4 w-4 shrink-0 text-slate-400" />
                  <input
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="Email"
                    className="w-full bg-transparent py-3 text-base outline-none"
                  />
                </label>

                <label className="flex items-center gap-3 rounded-lg border border-slate-300 px-3 focus-within:border-[#1B8BC4] focus-within:ring-2 focus-within:ring-[#1B8BC4]/20">
                  <Lock className="h-4 w-4 shrink-0 text-slate-400" />
                  <input
                    type={showPassword ? "text" : "password"}
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Parolă"
                    className="w-full bg-transparent py-3 text-base outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? "Ascunde parola" : "Arată parola"}
                    className="text-slate-400 hover:text-slate-600"
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </label>

                {error ? (
                  <p className="flex items-center gap-2 text-sm text-red-600">
                    <Info className="h-4 w-4" /> {error}
                  </p>
                ) : (
                  <p className="flex items-center gap-2 text-xs text-slate-500">
                    <Info className="h-4 w-4" /> Vei fi trimis automat la pagina rolului tău.
                  </p>
                )}

                <button
                  type="submit"
                  className="w-full rounded-lg bg-[#1B8BC4] py-3.5 text-sm font-bold uppercase tracking-wider text-white shadow-lg shadow-[#1B8BC4]/30 transition hover:bg-[#1677A8] active:scale-[0.98]"
                >
                  Intră în cont
                </button>
              </form>

              <div className="mt-6 border-t border-slate-200 pt-4">
                <p className="mb-2 text-center text-xs text-slate-500">Conturi demo · parola parola123 (terapeuții A.A., L., Ș. vin din orarul demo)</p>
                <div className="grid grid-cols-2 gap-2">
                  {DEMO_USERS.map((u) => (
                    <button
                      key={u.email}
                      type="button"
                      onClick={() => {
                        setEmail(u.email);
                        setPassword("parola123");
                        setError("");
                      }}
                      className="rounded-lg bg-slate-100 px-2 py-1.5 text-left text-xs hover:bg-slate-200"
                    >
                      <span className="block font-semibold">{u.name}</span>
                      <span className="text-slate-500">{roleLabel[u.role]}</span>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}