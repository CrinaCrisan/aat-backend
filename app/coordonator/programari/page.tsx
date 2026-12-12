import ProgramariClient from "./programari-client";

export default async function PaginaProgramari({
  searchParams,
}: {
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>;
}) {
  const sp = await searchParams;
  const data = typeof sp.data === "string" && /^\d{4}-\d{2}-\d{2}$/.test(sp.data) ? sp.data : undefined;
  return <ProgramariClient dataInitiala={data} adaugaInitial={sp.adauga === "1"} />;
}
