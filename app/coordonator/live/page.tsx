import VedereLive, { type FiltruLive } from "./vedere-live";

export default async function PaginaLive({
  searchParams,
}: {
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>;
}) {
  const { filtru } = await searchParams;
  const filtruInitial: FiltruLive =
    filtru === "active" || filtru === "disponibili" ? filtru : "toate";

  return <VedereLive filtruInitial={filtruInitial} />;
}