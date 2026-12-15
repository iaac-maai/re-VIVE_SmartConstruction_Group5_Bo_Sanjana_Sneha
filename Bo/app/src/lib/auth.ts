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
  /** Real accounts only: make one. "check-email" when the address has to be confirmed first. */
  signUp?(email: string, password: string, name: string): Promise<{ user: User | null; confirm: boolean }>;
  /** Real accounts only: email a link that opens /reset-password. */
  sendReset?(email: string): Promise<void>;
  /** Real accounts only: set a new password (on /reset-password, after the email link). */
  setPassword?(password: string): Promise<void>;
  /** Tells the app when the signed-in user changes outside a call (a confirmation or reset link, another tab). */
  onChange?(cb: (user: User | null, event?: string) => void): () => void;
}

/** "Continue as guest": no account, drawings stay in this browser. Works with or without real accounts. */
const GUEST_KEY = "revive.guest";
export const guestUser = (): User => ({ email: demoEmail("Guest"), name: "Guest" });
export function guestCurrent(): User | null {
  try {
    return localStorage.getItem(GUEST_KEY) ? guestUser() : null;
  } catch {
    return null;
  }
}
export function guestEnter(): User {
  localStorage.setItem(GUEST_KEY, "1");
  return guestUser();
}
export function guestLeave(): void {
  localStorage.removeItem(GUEST_KEY);
}

const KEY = "revive.demo-user";

/** One-tap demo accounts for the group; each keeps its own drawings in the browser. */
export const DEMO_PEOPLE = ["Bo", "Sanjana", "Sneha"] as const;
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
  /** True when the user came in from a password-reset email and should choose a new password. */
  recovering: boolean;
  signIn(email: string, password: string): Promise<void>;
  signOut(): Promise<void>;
  continueAsGuest(): void;
  /** Present only with real accounts. */
  signUp?: (email: string, password: string, name: string) => Promise<{ confirm: boolean }>;
  sendReset?: (email: string) => Promise<void>;
  setPassword?: (password: string) => Promise<void>;
}

export const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
