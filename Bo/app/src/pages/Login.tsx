import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router";
import { motion } from "motion/react";
import { useAuth } from "../lib/auth";
import { asset } from "../lib/asset";

type Mode = "login" | "register" | "forgot";

/** The ramp sketch, as the app traced it, drawing itself in beside the form. */
const SKETCH_SVG = "media/ramp-up-traced.svg";

/**
 * Log in, or sign up ("Don't have an account?") with real accounts, or ask for a new password.
 * With the demo log-in (no Supabase keys at build time) there is no sign-up: any email works.
 */
export default function Login() {
  const { user, signIn, kind, signUp, sendReset } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  // after logging in: back where you were going (e.g. the upload page), otherwise the landing page
  const from = (location.state as { from?: string } | null)?.from ?? "/";
  const [mode, setMode] = useState<Mode>("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sketch, setSketch] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    fetch(asset(SKETCH_SVG))
      .then((r) => r.text())
      .then((t) => live && setSketch(/ d="([^"]+)"/.exec(t)?.[1] ?? null))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, []);

  if (user) return <Navigate to={from} replace />;

  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    setSent(null);
    try {
      await work();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  };

  const enter = (mail: string, pass: string) =>
    run(async () => {
      await signIn(mail, pass);
      navigate(from, { replace: true });
    });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (mode === "login") return void enter(email, password);
    if (mode === "register")
      return void run(async () => {
        if (!name.trim()) throw new Error("Enter your name.");
        if (password.length < 8) throw new Error("Use at least 8 characters for the password.");
        // demo log-in: no accounts to make, signing up is logging in
        if (!signUp) {
          await signIn(email, password);
          return void navigate(from, { replace: true });
        }
        const r = await signUp(email, password, name);
        if (r.confirm) setSent(`Almost there. We sent a link to ${email.trim()}: open it to confirm your email, then you're in.`);
        else navigate(from, { replace: true });
      });
    if (mode === "forgot" && sendReset)
      return void run(async () => {
        await sendReset(email);
        setSent(`If there's an account for ${email.trim()}, a link to choose a new password is on its way.`);
      });
  };

  const switchTo = (m: Mode) => {
    setMode(m);
    setError(null);
    setSent(null);
  };

  const title = mode === "register" ? "Sign up." : mode === "forgot" ? "New password." : "Log in.";
  const action = mode === "register" ? (busy ? "Creating your account…" : "Sign up") : mode === "forgot" ? (busy ? "Sending…" : "Email me a link") : busy ? "Logging in…" : "Log in";

  return (
    <div className="auth">
      <div className="tone-cobalt">
        <h1 className="giant auth-giant">
          Draw it.
          <br />
          Redraw it.
        </h1>
        <svg className="stroke auth-sketch" viewBox="0 0 297 210" aria-hidden="true">
          {sketch && (
            <motion.path d={sketch} fill="none" stroke="currentColor" strokeWidth={0.9} strokeLinecap="round" strokeLinejoin="round" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 3.2, ease: "easeInOut" }} />
          )}
        </svg>
        <p className="say">Your drawings, their simulations and robot files, in one place.</p>
      </div>
      <div className="form-side tone-white">
        <form className="form-line" style={{ maxWidth: 440 }} onSubmit={submit} noValidate>
          <h2 className="sec-h">{title}</h2>

          {mode === "forgot" && <p className="caption">Enter the email you registered with. We'll send you a link to choose a new password.</p>}

          {mode === "register" && (
            <label className="field">
              <span>Name</span>
              <input className="input" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" placeholder="Your name" required />
            </label>
          )}
          <label className="field">
            <span>Email</span>
            <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" placeholder="email@gmail.com" required />
          </label>
          {mode !== "forgot" && (
            <label className="field">
              <span>Password</span>
              <input
                className="input"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete={mode === "register" ? "new-password" : "current-password"}
                placeholder={mode === "register" ? "At least 8 characters" : "Your password"}
                required
              />
            </label>
          )}
          {error && (
            <p className="note bad" role="alert">
              {error}
            </p>
          )}
          {sent && (
            <p className="note" role="status">
              {sent}
            </p>
          )}
          <div className="row" style={{ alignItems: "center" }}>
            <button className="pill primary" type="submit" disabled={busy}>
              {action} <span aria-hidden="true">✳</span>
            </button>
            {mode === "login" && sendReset && (
              <button type="button" className="linkish" onClick={() => switchTo("forgot")}>
                Forgot your password?
              </button>
            )}
            {mode === "forgot" && (
              <button type="button" className="linkish" onClick={() => switchTo("login")}>
                Back to log in
              </button>
            )}
          </div>
          {mode === "login" && (
            <p className="switch-way">
              Don&rsquo;t have an account?{" "}
              <button type="button" className="linkish" onClick={() => switchTo("register")}>
                Sign up here
              </button>
            </p>
          )}
          {mode === "register" && (
            <p className="switch-way">
              Already have an account?{" "}
              <button type="button" className="linkish" onClick={() => switchTo("login")}>
                Log in
              </button>
            </p>
          )}
          <p className="caption">
            {kind === "demo"
              ? "Demo log-in: nothing is checked, stored or sent. Drawings stay in this browser."
              : "Your account is kept by Supabase. Your drawings stay in this browser."}{" "}
            <Link to="/">Back to the start</Link>
          </p>
        </form>
      </div>
    </div>
  );
}
