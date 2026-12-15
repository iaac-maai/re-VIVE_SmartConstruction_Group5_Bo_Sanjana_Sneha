import { createClient, type SupabaseClient, type User as SbUser } from "@supabase/supabase-js";
import type { AuthService, User } from "./auth";

/**
 * Real accounts through Supabase Auth (email + password): sign up with an email confirmation,
 * log in, reset a forgotten password by email. Only the account lives at Supabase; drawings still
 * stay in the browser they were made in.
 *
 * Set at build time (Render › revive › Environment):
 *   VITE_SUPABASE_URL              https://<project>.supabase.co
 *   VITE_SUPABASE_PUBLISHABLE_KEY  the project's publishable (anon) key, safe in a web page
 * Supabase › Authentication › URL Configuration: Site URL = the app's address, and the same
 * address with /** under Redirect URLs, so the confirmation and reset links come back here.
 */
export class SupabaseAuth implements AuthService {
  readonly kind = "server" as const;
  private sb: SupabaseClient;
  private user: User | null = null;

  constructor(url: string, key: string) {
    this.sb = createClient(url, key, { auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true } });
    // the session is read back from this browser's storage straight away, so a reload stays signed in
    try {
      const ref = new URL(url).hostname.split(".")[0];
      const raw = localStorage.getItem(`sb-${ref}-auth-token`);
      const saved = raw ? (JSON.parse(raw) as { user?: SbUser }) : null;
      if (saved?.user) this.user = toUser(saved.user);
    } catch {
      /* no saved session */
    }
  }

  current(): User | null {
    return this.user;
  }

  async signIn(email: string, password: string): Promise<User> {
    const { data, error } = await this.sb.auth.signInWithPassword({ email: email.trim(), password });
    if (error) throw new Error(say(error.message));
    this.user = toUser(data.user);
    return this.user;
  }

  async signUp(email: string, password: string, name: string) {
    const { data, error } = await this.sb.auth.signUp({
      email: email.trim(),
      password,
      options: { data: { name: name.trim() }, emailRedirectTo: `${window.location.origin}/login` },
    });
    if (error) throw new Error(say(error.message));
    // with email confirmation on, there is no session until the link in the email is opened
    if (data.session && data.user) {
      this.user = toUser(data.user);
      return { user: this.user, confirm: false };
    }
    return { user: null, confirm: true };
  }

  async sendReset(email: string) {
    const { error } = await this.sb.auth.resetPasswordForEmail(email.trim(), { redirectTo: `${window.location.origin}/reset-password` });
    if (error) throw new Error(say(error.message));
  }

  async setPassword(password: string) {
    const { data, error } = await this.sb.auth.updateUser({ password });
    if (error) throw new Error(say(error.message));
    this.user = toUser(data.user);
  }

  async signOut(): Promise<void> {
    await this.sb.auth.signOut();
    this.user = null;
  }

  onChange(cb: (user: User | null, event?: string) => void) {
    const { data } = this.sb.auth.onAuthStateChange((event, session) => {
      this.user = session?.user ? toUser(session.user) : null;
      cb(this.user, event);
    });
    return () => data.subscription.unsubscribe();
  }
}

function toUser(u: SbUser): User {
  const email = (u.email ?? "").toLowerCase();
  const meta = (u.user_metadata ?? {}) as { name?: string };
  const local = email.split("@")[0] ?? "you";
  return { email, name: meta.name?.trim() || local.charAt(0).toUpperCase() + local.slice(1) };
}

/** Supabase's messages, in the app's words. */
function say(m: string): string {
  if (/invalid login credentials/i.test(m)) return "That email and password don't match. Try again, or reset your password.";
  if (/email not confirmed/i.test(m)) return "Confirm your email first: open the link we sent you.";
  if (/already registered|already been registered/i.test(m)) return "There's already an account with this email. Log in instead.";
  if (/password should be at least/i.test(m)) return "Use at least 8 characters for the password.";
  if (/rate limit|too many/i.test(m)) return "Too many tries. Wait a minute and try again.";
  return m;
}
