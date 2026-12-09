import { useState, type FormEvent } from "react";
import { PixelScroll } from "../components/pixel/PixelScroll";

/** Set the team's address here; while it is empty the form says so instead of pretending to send. */
const CONTACT_EMAIL = "";

const TOPICS = ["The project", "The robot", "The data", "Trying a drawing"] as const;

export default function Contact() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [topic, setTopic] = useState<(typeof TOPICS)[number]>("The project");
  const [message, setMessage] = useState("");
  const ready = CONTACT_EMAIL !== "";

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!ready) return;
    const subject = encodeURIComponent(`re:VIVE · ${topic} · ${name}`);
    const body = encodeURIComponent(`${message}\n\n${name} <${email}>`);
    window.location.href = `mailto:${CONTACT_EMAIL}?subject=${subject}&body=${body}`;
  };

  return (
    <>
      <PixelScroll />

      <section className="tone-cobalt giant-hero contact-hero">
        <h1 className="giant">Say hello.</h1>
        <div className="wrap giant-foot">
          <ul className="ovals" aria-label="Who we are">
            <li>IAAC</li>
            <li>Smart Construction</li>
          </ul>
          <p className="say">Questions about the drawing, the robot or the data: write to the team.</p>
        </div>
      </section>

      <section className="tone-white sec-pad">
        <div className="wrap sec-split">
          <div className="sec-stack">
            <h2 className="sec-h">One message, one answer.</h2>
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
              <button className="pill solid-neon" type="submit" disabled={!ready}>
                Send message <span aria-hidden="true">✳</span>
              </button>
            </div>
            {!ready && <p className="caption">The team address is not set yet, so this form cannot send.</p>}
          </form>
        </div>
      </section>
    </>
  );
}
