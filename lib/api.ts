import { clearStoredUser } from "@/lib/store";

// Legătura cu backend-ul (FastAPI)
export function apiUrl() {
  if (process.env.NEXT_PUBLIC_API_URL) return process.env.NEXT_PUBLIC_API_URL.replace(/\/+$/, "");
  // local: același calculator care servește pagina, port 8000 (merge și de pe telefon)
  const host = typeof window === "undefined" ? "localhost" : window.location.hostname;
  return `http://${host}:8000`;
}

type Detail = string | { code?: string; message?: string; problems?: string[] } | { msg: string }[] | null | undefined;

function messageOf(detail: Detail, status: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg).join("; ") || `Eroare ${status}`;
  if (detail && typeof detail === "object" && "message" in detail && detail.message) return detail.message;
  if (status === 401) return "Sesiunea a expirat. Intră din nou în cont.";
  if (status === 403) return "Nu ai drepturi pentru această acțiune.";
  return `Eroare ${status}`;
}

export class ApiError extends Error {
  constructor(public status: number, public detail: Detail) {
    super(messageOf(detail, status));
  }
  get code(): string | undefined {
    return this.detail && typeof this.detail === "object" && !Array.isArray(this.detail) ? this.detail.code : undefined;
  }
  get problems(): string[] {
    const d = this.detail;
    return d && typeof d === "object" && !Array.isArray(d) && d.problems ? d.problems : [];
  }
}

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return e.problems.length > 1 ? e.problems.join(" · ") : e.message;
  return "Nu mă pot conecta la server. Verifică internetul și încearcă din nou.";
}

async function request(path: string, options: RequestInit, token?: string): Promise<Response> {
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData)) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(apiUrl() + path, { ...options, headers });
  if (res.status === 401 && token) clearStoredUser(); // token expirat → înapoi la login
  return res;
}

export async function api<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const res = await request(path, options, token);
  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data?.detail);
  return data as T;
}

export function post<T>(path: string, body: unknown, token?: string) {
  return api<T>(path, { method: "POST", body: JSON.stringify(body ?? {}) }, token);
}

export function put<T>(path: string, body: unknown, token?: string) {
  return api<T>(path, { method: "PUT", body: JSON.stringify(body) }, token);
}

export function patch<T>(path: string, body: unknown, token?: string) {
  return api<T>(path, { method: "PATCH", body: JSON.stringify(body) }, token);
}

export function del(path: string, token?: string) {
  return api<null>(path, { method: "DELETE" }, token);
}

export async function upload<T>(path: string, form: FormData, token?: string): Promise<T> {
  return api<T>(path, { method: "POST", body: form }, token);
}

export async function download(path: string, filename: string, token?: string) {
  const res = await request(path, {}, token);
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new ApiError(res.status, data?.detail);
  }
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await res.blob());
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
