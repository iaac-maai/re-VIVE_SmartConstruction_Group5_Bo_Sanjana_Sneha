import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router";
import { motion } from "motion/react";
import { DEMO_PEOPLE, demoEmail, useAuth } from "../lib/auth";
import { RECORDED_STROKE } from "../lib/recordedStroke";

type Mode = "login" | "register" | "forgot";

/**
 * Three ways in: log in, register (real accounts only), or continue as a guest (less prominent).
 * With the demo log-in (no Supabase keys at build time) there is no register: any email works.
 */
export default function Login() {
  const { user, signIn, kind, signUp, sendReset, continueAsGuest } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/dashboard";
  const [mode, setMode] = useState<Mode>("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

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
    if (mode === "register" && signUp)
      return void run(async () => {
        if (!name.trim()) throw new Error("Enter your name.");
        if (password.length < 8) throw new Error("Use at least 8 characters for the password.");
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

  const guest = () => {
    continueAsGuest();
    navigate(from, { replace: true });
  };

  const switchTo = (m: Mode) => {
    setMode(m);
    setError(null);
    setSent(null);
  };

  const title = mode === "register" ? "Register." : mode === "forgot" ? "New password." : "Log in.";
  const action = mode === "register" ? (busy ? "Creating your account…" : "Create account") : mode === "forgot" ? (busy ? "Sending…" : "Email me a link") : busy ? "Logging in…" : "Log in";

  return (
    <div className="auth">
      <div className="tone-cobalt">
        <h1 className="giant auth-giant">
          Draw it.
          <br />
          Redraw it.
        </h1>
        <svg className="stroke" viewBox={`0 0 ${RECORDED_STROKE.width} ${RECORDED_STROKE.height}`} aria-hidden="true">
          <motion.path d={RECORDED_STROKE.d} fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 2.2, ease: "easeInOut" }} />
        </svg>
        <p className="say">Your drawings, their simulations and robot files, in one place.</p>
      </div>
      <div className="form-side tone-white">
        <form className="form-line" style={{ maxWidth: 440 }} onSubmit={submit} noValidate>
          {signUp && mode !== "forgot" && (
            <div className="topics auth-tabs" role="tablist" aria-label="Log in or register">
              <button type="button" role="tab" aria-selected={mode === "login"} aria-pressed={mode === "login"} onClick={() => switchTo("login")}>
                Log in
              </button>
              <button type="button" role="tab" aria-selected={mode === "register"} aria-pressed={mode === "register"} onClick={() => switchTo("register")}>
                Register
              </button>
            </div>
          )}
          <h2 className="sec-h">{title}</h2>

          {kind === "demo" && mode === "login" && (
            <div className="demo-people">
              <p className="caption">One tap for the group:</p>
              <div className="topics">
                {DEMO_PEOPLE.map((n) => (
                  <button key={n} type="button" disabled={busy} onClick={() => void enter(demoEmail(n), "demo")}>
                    {n}
                  </button>
                ))}
              </div>
              <p className="caption">Or with your own email:</p>
            </div>
          )}
          {mode === "forgot" && <p className="caption">Enter the email you registered with. We'll send you a link to choose a new password.</p>}

          {mode === "register" && (
            <label className="field">
              <span>Name</span>
              <input className="input" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" placeholder="Sanjana" required />
            </label>
          )}
          <label className="field">
            <span>Email</span>
            <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" placeholder="name@students.iaac.net" required />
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
          <div className="guest-way">
            <span className="caption">Just looking?</span>
            <button type="button" className="linkish" disabled={busy} onClick={guest}>
              Continue as guest
            </button>
          </div>
          <p className="caption">
            {kind === "demo"
              ? "Demo log-in: nothing is checked, stored or sent. Drawings stay in this browser."
              : "Your account is kept by Supabase. Your drawings stay in this browser; as a guest they stay here too."}{" "}
            <Link to="/">Back to the start</Link>
          </p>
        </form>
      </div>
    </div>
  );
}
