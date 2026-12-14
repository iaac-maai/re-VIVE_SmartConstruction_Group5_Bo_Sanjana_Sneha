import { useState, type FormEvent } from "react";
import { PixelScroll } from "../components/pixel/PixelScroll";

/** Every message goes to the whole team. */
const TEAM_EMAILS = ["bo.de.roeck@students.iaac.net", "sanjana.kiran@students.iaac.net", "sneha.sachin.shenoy@students.iaac.net"] as const;

/**
 * Sent through FormSubmit (formsubmit.co): no server or key of ours. The first message ever sent makes
 * FormSubmit email Bo a one-time "activate this form" link; after that click, every message reaches all
 * three addresses (Bo directly, Sanjana and Sneha in cc). If the service cannot be reached, the visitor's
 * own mail app opens with the message filled in, addressed to all three.
 */
const FORM_URL = `https://formsubmit.co/ajax/${TEAM_EMAILS[0]}`;

const TOPICS = ["The project", "The robot", "The data", "Trying a drawing", "Something broke"] as const;

type Status = "idle" | "sending" | "sent" | "mailto";

export default function Contact() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [topic, setTopic] = useState<(typeof TOPICS)[number]>("The project");
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState<Status>("idle");

  const openMail = (subject: string) => {
    const body = encodeURIComponent(`${message}\n\n${name} <${email}>`);
    window.location.href = `mailto:${TEAM_EMAILS.join(",")}?subject=${encodeURIComponent(subject)}&body=${body}`;
    setStatus("mailto");
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (status === "sending") return;
    const subject = `re:VIVE feedback · ${topic} · ${name}`;
    setStatus("sending");
    try {
      const r = await fetch(FORM_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          name,
          email,
          topic,
          message,
          _subject: subject,
          _replyto: email,
          _cc: TEAM_EMAILS.slice(1).join(","),
          _template: "table",
          _captcha: "false",
        }),
      });
      const res = (await r.json().catch(() => ({}))) as { success?: string | boolean };
      if (!r.ok || String(res.success) !== "true") throw new Error("not sent");
      setStatus("sent");
      setMessage("");
    } catch {
      openMail(subject);
    }
  };

  return (
    <>
      <PixelScroll />

      <section className="tone-cobalt giant-hero contact-hero">
        <h1 className="giant">Feedback.</h1>
        <div className="wrap giant-foot">
          <ul className="ovals" aria-label="Who we are">
            <li>IAAC</li>
            <li>Smart Construction</li>
          </ul>
          <p className="say">Tried a drawing? Something worked, or broke? Tell the team: every message reaches all three of us.</p>
        </div>
      </section>

      <section className="tone-white sec-pad">
        <div className="wrap sec-split">
          <div className="sec-stack">
            <h2 className="sec-h">One message, all three of us.</h2>
            <dl className="rules mid">
              <div>
                <dt>Barcelona</dt>
                <dd>Institute for Advanced Architecture of Catalonia</dd>
              </div>
              <div>
                <dt>Bo, Sanjana, Sneha</dt>
                <dd>the team</dd>
              </div>
            </dl>
          </div>
          <form className="form-line" onSubmit={submit}>
            <label className="field">
              <span>Name</span>
              <input className="input" value={name} onChange={(e) => setName(e.target.value)} required autoComplete="name" />
            </label>
            <label className="field">
              <span>Email</span>
              <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
            </label>
            <fieldset className="field" style={{ border: 0, padding: 0, margin: 0 }}>
              <legend style={{ marginBottom: 8 }}>About</legend>
              <div className="topics">
                {TOPICS.map((t) => (
                  <button key={t} type="button" aria-pressed={topic === t} onClick={() => setTopic(t)}>
                    {t}
                  </button>
                ))}
              </div>
            </fieldset>
            <label className="field">
              <span>Message</span>
              <textarea className="input" value={message} onChange={(e) => setMessage(e.target.value)} required rows={6} />
            </label>
            <div className="row">
              <button className="pill solid-neon" type="submit" disabled={status === "sending"}>
                {status === "sending" ? "Sending…" : "Send message"} <span aria-hidden="true">✳</span>
              </button>
            </div>
            <p className="caption" role="status">
              {status === "sent" && "Sent. Thank you: Bo, Sanjana and Sneha will read it."}
              {status === "mailto" && "Your mail app should open with the message ready, addressed to the three of us. Press send there."}
            </p>
          </form>
        </div>
      </section>
    </>
  );
}
