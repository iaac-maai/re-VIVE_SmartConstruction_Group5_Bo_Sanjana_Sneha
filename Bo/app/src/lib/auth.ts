import { createContext, useContext } from "react";

/**
 * Sign-in behind one interface, so the demo can be swapped for a real provider
 * (e.g. Supabase or the IAAC account) without touching any page.
 */
export interface User {
  email: string;
  name: string;
}

export interface AuthService {
  readonly kind: "demo" | "server";
  current(): User | null;
  signIn(email: string, password: string): Promise<User>;
  signOut(): Promise<void>;
}

const KEY = "revive.demo-user";

/** One-tap demo accounts for the group; each keeps its own drawings in the browser. */
export const DEMO_PEOPLE = ["Bo", "Sanjana", "Sneha"] as const;
/** "Continue as guest" on the log-in page. */
export const GUEST = "Guest";
export const demoEmail = (name: string) => `${name.toLowerCase()}@revive.demo`;

/**
 * DEMO ONLY. Nothing is checked and the password is never stored or sent anywhere:
 * this only remembers who is using this browser, so the dashboard can be built and tested.
 */
export class DemoAuth implements AuthService {
  readonly kind = "demo" as const;
  current(): User | null {
    try {
      const raw = localStorage.getItem(KEY);
      return raw ? (JSON.parse(raw) as User) : null;
    } catch {
      return null;
    }
  }
  async signIn(email: string, password: string): Promise<User> {
    const clean = email.trim().toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(clean)) throw new Error("Enter a valid email address.");
    if (password.length === 0) throw new Error("Enter a password.");
    const local = clean.split("@")[0]!;
    const user = { email: clean, name: local.charAt(0).toUpperCase() + local.slice(1) };
    localStorage.setItem(KEY, JSON.stringify(user));
    return user;
  }
  async signOut(): Promise<void> {
    localStorage.removeItem(KEY);
  }
}

export interface AuthState {
  user: User | null;
  kind: AuthService["kind"];
  signIn(email: string, password: string): Promise<void>;
  signOut(): Promise<void>;
}

export const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
