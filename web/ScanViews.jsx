import React from "react";
import { ChevronRight, Layers3 } from "lucide-react";
import { Badge, Empty } from "./common.jsx";

function FindingTable({ rows, onOpen, scan }) {
  return rows.length ? (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>Finding / location</th>
            <th>Severity</th>
            <th>Detector</th>
            <th>Decision</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((f) => (
            <tr key={f.id}>
              <td>
                <button className="finding-name" onClick={() => onOpen(f)}>
                  {f.title}
                </button>
                <small className="mono">
                  {f.path}:{f.line}
                </small>
              </td>
              <td>
                <Badge value={f.severity} />
              </td>
              <td>{f.engines.join(" + ")}</td>
              <td className="cap">{scan.decisions[f.id] || "open"}</td>
              <td>
                <button
                  className="icon"
                  aria-label={"Inspect " + f.title}
                  onClick={() => onOpen(f)}
                >
                  <ChevronRight size={16} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <Empty title="No matching findings">
      <p>Review scan coverage or adjust the filters.</p>
    </Empty>
  );
}
function Coverage({ scan }) {
  const ev = scan.evaluation;
  return (
    <div className="two">
      <section className="panel">
        <h2>Analysis engines</h2>
        {Object.entries(scan.engines).map(([k, v]) => (
          <div className="engine" key={k}>
            <span>
              <Layers3 size={15} />
              {k}
            </span>
            <b>{v}</b>
          </div>
        ))}
        {scan.warnings.map((w, i) => (
          <p className="warn" key={i}>
            {w}
          </p>
        ))}
      </section>
      <section className="panel">
        <div className="eyebrow">CLASSIFIER EVALUATION</div>
        <h2>Naive Bayes baseline</h2>
        <p>
          {ev.train} curated training snippets and {ev.holdout} synthetic
          holdout snippets. Scores indicate resemblance to review examples.
        </p>
        <div className="numbers">
          {["precision", "recall", "f1"].map((k) => (
            <div key={k}>
              <strong>{(ev[k] * 100).toFixed(1)}%</strong>
              <small>{k}</small>
            </div>
          ))}
        </div>
        <p className="note">
          Holdout counts: {ev.confusion.tp} true positives, {ev.confusion.fp}{" "}
          false positives, {ev.confusion.tn} true negatives, {ev.confusion.fn}{" "}
          false negatives.
        </p>
      </section>
    </div>
  );
}

export { FindingTable, Coverage };
