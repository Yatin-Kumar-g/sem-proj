import React, { useState } from "react";
import { Check, FileCode2, LoaderCircle } from "lucide-react";
import { Badge, Btn, Modal } from "./common.jsx";

function Inspector({ finding: f, scan, close, act }) {
  const [busy, setBusy] = useState(""),
    [error, setError] = useState("");
  async function review(action) {
    setBusy(action);
    setError("");
    try {
      await act(f, action);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }
  const lines = scan.files[f.path].split(/\r?\n/),
    patch = f.patch,
    status = scan.decisions[f.id] || "open";
  const old = patch ? lines[patch.line - 1] : "",
    next = patch
      ? old.slice(0, patch.column) +
        patch.new +
        old.slice(patch.column + patch.old.length)
      : "";
  return (
    <Modal title="Finding inspector" wide close={() => !busy && close()}>
      <div className="inspect">
        <div className="line">
          <Badge value={f.severity} />
          <span className="mono">
            {f.rule} · {f.cwe}
          </span>
        </div>
        <h2>{f.title}</h2>
        <p>{f.reason}</p>
        <div className="source-head">
          <FileCode2 size={15} />
          {f.path} · L{f.line}
        </div>
        <div className="code">
          {lines.map((l, i) =>
            i >= f.line - 3 && i < Math.min(f.end + 2, f.line + 14) ? (
              <div
                key={i}
                className={i + 1 >= f.line && i + 1 <= f.end ? "highlight" : ""}
              >
                <span>{i + 1}</span>
                <code>{l || " "}</code>
              </div>
            ) : null,
          )}
        </div>
        <div className="evidence">
          <div>
            <small>DETECTION</small>
            {f.engines.join(" + ")}
          </div>
          <div>
            <small>ML REVIEW SCORE</small>
            {(100 * f.score).toFixed(1)}%
          </div>
          <div>
            <small>DECISION</small>
            {status}
          </div>
        </div>
        <h3>Recommended fix</h3>
        <p>{f.fix}</p>
        {patch && (
          <div className="diff">
            <code>− {old}</code>
            <code>+ {next}</code>
          </div>
        )}
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <div className="actions">
          <Btn
            disabled={!!busy || status === "applied"}
            onClick={() =>
              review(status === "dismissed" ? "reopen" : "dismiss")
            }
          >
            {status === "dismissed" ? "Reopen finding" : "Dismiss finding"}
          </Btn>
          {patch && (
            <Btn
              kind="primary"
              disabled={!!busy || status === "applied"}
              onClick={() => review("apply")}
            >
              {busy === "apply" ? <LoaderCircle className="spin" /> : <Check />}
              {status === "applied"
                ? "Applied"
                : busy === "apply"
                  ? "Validating…"
                  : "Apply fix & rescan"}
            </Btn>
          )}
        </div>
      </div>
    </Modal>
  );
}

export { Inspector };
