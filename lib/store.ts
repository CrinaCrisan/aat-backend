// Unde ținem utilizatorul logat în browser (folosit de lib/auth și lib/api)
export const USER_KEY = "aat-user";
export const AUTH_EVENT = "aat-auth";

export function clearStoredUser() {
  try {
    localStorage.removeItem(USER_KEY);
  } catch {
    // stocare indisponibilă (ex. navigare privată strictă)
  }
  window.dispatchEvent(new Event(AUTH_EVENT));
}
