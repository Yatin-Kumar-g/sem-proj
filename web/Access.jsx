import React, { useState } from "react";
import {
  ArrowRight,
  FileCode2,
  Fingerprint,
  FlaskConical,
  LoaderCircle,
  ScanLine,
} from "lucide-react";
import { api, Brand, Btn } from "./common.jsx";

function Access({ enter }) {
  const [mode, setMode] = useState("Sign in"),
    [error, setError] = useState(""),
    [busy, setBusy] = useState("");
  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy("account");
    const form = Object.fromEntries(new FormData(event.currentTarget));
    try {
      const u = await api(mode === "Sign in" ? "/login" : "/register", form);
      await enter(u);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }
  async function demo() {
    setBusy("demo");
    setError("");
    try {
      const d = await api("/demo", {});
      await enter(d.user, d.project);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }
  return (
    <div className="access">
      <section className="splash">
        <Brand />
        <div className="splash-body">
          <div className="eyebrow">
            <span className="signal" /> SOURCE SECURITY WORKBENCH
          </div>
          <h1>
            Find the risk. <br />
            <span>Review the fix.</span>
          </h1>
          <p>
            Trace Python and JavaScript findings back to the line of code, then
            validate your changes with a second scan.
          </p>
          <div className="sample">
            <div className="sample-head">
              <span>
                <FileCode2 size={15} /> catalog.py
              </span>
              <small>SAMPLE FINDING</small>
            </div>
            <div className="sample-body">
              <code>
                <em>05</em> <b>def</b> fetch_catalog(endpoint):
              </code>
              <code className="sample-line">
                <em>06</em> requests.get(endpoint, <strong>verify=False</strong>
                )
              </code>
            </div>
            <div className="sample-foot">
              <Fingerprint size={16} /> NF101 <span>·</span> TLS verification
              disabled
            </div>
          </div>
        </div>
        <div className="splash-base">
          <ScanLine size={16} /> NeuralForge <span>/</span> Analysis workspace
        </div>
      </section>
      <main className="auth">
        <div>
          <div className="eyebrow">WORKSPACE ACCESS</div>
          <h2>
            {mode === "Sign in" ? "Welcome back." : "Create your account."}
          </h2>
          <div className="tabs">
            {["Sign in", "Register"].map((x) => (
              <button
                key={x}
                className={x === mode ? "active" : ""}
                onClick={() => {
                  setMode(x);
                  setError("");
                }}
              >
                {x}
              </button>
            ))}
          </div>
          <form key={mode} onSubmit={submit}>
            {mode === "Register" && (
              <label>
                Name
                <input
                  name="name"
                  required
                  maxLength={80}
                  autoComplete="name"
                />
              </label>
            )}
            <label>
              Email address
              <input
                name="email"
                type="email"
                placeholder="you@example.com"
                required
                autoComplete="email"
              />
            </label>
            <label>
              Password
              <input
                name="password"
                type="password"
                minLength={10}
                maxLength={256}
                placeholder={
                  mode === "Register"
                    ? "At least 10 characters"
                    : "Enter your password"
                }
                required
                autoComplete={
                  mode === "Register" ? "new-password" : "current-password"
                }
              />
            </label>
            {error && (
              <p role="alert" className="error">
                {error}
              </p>
            )}
            <Btn kind="primary full" disabled={!!busy}>
              {busy === "account"
                ? "Opening…"
                : mode === "Sign in"
                  ? "Sign in"
                  : "Create account"}
              <ArrowRight size={16} />
            </Btn>
          </form>
          <div className="divider">or explore a sample project</div>
          <Btn kind="full" disabled={!!busy} onClick={demo}>
            {busy === "demo" ? (
              <LoaderCircle className="spin" />
            ) : (
              <FlaskConical />
            )}
            {busy === "demo"
              ? "Scanning sample project…"
              : "Open demo workspace"}
          </Btn>
        </div>
      </main>
    </div>
  );
}

export { Access };
