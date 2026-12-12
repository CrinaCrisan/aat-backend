import type { ReactNode } from "react";

export function PageHero({
  eticheta,
  titlu,
  subtitlu,
}: {
  eticheta: string;
  titlu: ReactNode;
  subtitlu?: ReactNode;
}) {
  return (
    <section className="bg-navy pb-32 pt-12">
      <div className="mx-auto max-w-[1240px] px-6 md:px-10">
        <span className="inline-block rounded border-[1.5px] border-brand-orange px-3 py-2 text-xs font-bold tracking-[0.16em] text-brand-orange">
          {eticheta}
        </span>
        <h1 className="mb-2.5 mt-5 font-display text-4xl font-extrabold leading-tight tracking-tight text-white md:text-5xl">
          {titlu}
        </h1>
        {subtitlu && <p className="text-[17px] leading-relaxed text-slate-300">{subtitlu}</p>}
      </div>
    </section>
  );
}