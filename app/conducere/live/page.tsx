import VedereLive, { type FiltruLive } from "@/app/coordonator/live/vedere-live";

export default async function PaginaLiveConducere({
  searchParams,
}: {
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>;
}) {
  const { filtru } = await searchParams;
  const filtruInitial: FiltruLive =
    filtru === "active" || filtru === "disponibili" ? filtru : "toate";

  return <VedereLive filtruInitial={filtruInitial} />;
}