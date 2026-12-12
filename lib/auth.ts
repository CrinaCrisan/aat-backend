import { useEffect, useMemo, useSyncExternalStore } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { AUTH_EVENT, USER_KEY, clearStoredUser } from "@/lib/store";

export type Role = "terapeut" | "coordonator" | "conducere";
export type User = { email: string; name: string; role: Role; token: string };

// Conturile demo (backend: seed.py / importul foii „Demo 10 copii”); parola: parola123
export const DEMO_USERS: { email: string; name: string; role: Role }[] = [
  { email: "coordonator@aat.ro", name: "Maria Coordonator", role: "coordonator" },
  { email: "conducere@aat.ro", name: "Ion Conducere", role: "conducere" },
  { email: "terapeut.aa@aat.ro", name: "A.A.", role: "terapeut" },
  { email: "terapeut.l@aat.ro", name: "L.", role: "terapeut" },
  { email: "terapeut.s@aat.ro", name: "Ș.", role: "terapeut" },
];

export const homeFor: Record<Role, string> = {
  terapeut: "/terapeut",
  coordonator: "/coordonator",
  conducere: "/conducere",
};

export const roleLabel: Record<Role, string> = {
  terapeut: "Terapeut",
  coordonator: "Coordonator",
  conducere: "Conducere",
};

export async function login(email: string, password: string): Promise<User> {
  const { access_token } = await api<{ access_token: string }>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email: email.trim().toLowerCase(), password }),
  });
  const me = await api<{ email: string; full_name?: string; role: string }>("/me", {}, access_token);
  const user: User = {
    email: me.email,
    name: me.full_name ?? me.email,
    role: me.role.toLowerCase() as Role,
    token: access_token,
  };
  localStorage.setItem(USER_KEY, JSON.stringify(user));
  window.dispatchEvent(new Event(AUTH_EVENT));
  return user;
}

export function logout() {
  clearStoredUser();
}

function subscribe(callback: () => void) {
  window.addEventListener("storage", callback);
  window.addEventListener(AUTH_EVENT, callback);
  return () => {
    window.removeEventListener("storage", callback);
    window.removeEventListener(AUTH_EVENT, callback);
  };
}

const noSubscribe = () => () => {};

function readStored(): string | null {
  try {
    return localStorage.getItem(USER_KEY);
  } catch {
    return null;
  }
}

function parse(raw: string | null): User | null {
  if (!raw) return null;
  try {
    const u = JSON.parse(raw) as User;
    // conturile vechi, de test, nu au token → trebuie login din nou
    return u?.token ? u : null;
  } catch {
    return null;
  }
}

// Utilizatorul logat (sau null)
export function useUser() {
  const raw = useSyncExternalStore(subscribe, readStored, () => null);
  const ready = useSyncExternalStore(noSubscribe, () => true, () => false);
  const user = useMemo(() => parse(raw), [raw]);
  return { user, ready };
}

// Protejează o pagină: fără login → /login; alt rol → pagina rolului lui
export function useRequireRole(role: Role) {
  const { user, ready } = useUser();
  const router = useRouter();

  useEffect(() => {
    if (!ready) return;
    if (!user) router.replace("/login");
    else if (user.role !== role) router.replace(homeFor[user.role]);
  }, [ready, user, role, router]);

  return { user, allowed: ready && user?.role === role };
}
