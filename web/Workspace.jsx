import React, { useState, useEffect } from "react";
import {
  Activity,
  ArrowDownToLine,
  ArrowRight,
  Braces,
  ChevronRight,
  CircleAlert,
  Code2,
  FileCode2,
  Fingerprint,
  Folder,
  FolderOpen,
  GitCompareArrows,
  History,
  LayoutDashboard,
  LogOut,
  Plus,
  Radar,
  ScanLine,
  Search,
} from "lucide-react";
import { api, date, Brand, Badge, Empty, Btn, Modal } from "./common.jsx";
import { FindingTable, Coverage } from "./ScanViews.jsx";
import { UploadForm } from "./UploadForm.jsx";
import { Inspector } from "./Inspector.jsx";

const nav = [
  ["Overview", LayoutDashboard],
  ["Findings", Fingerprint],
  ["History", History],
  ["Coverage", Radar],
];
function Workspace({ user, initial, leave }) {
  const [projects, setProjects] = useState([]),
    [pid, setPid] = useState(initial || null),
    [history, setHistory] = useState([]),
    [sid, setSid] = useState(null),
    [scan, setScan] = useState(null);
  const [changes, setChanges] = useState(null);
  const [tab, setTab] = useState("Overview"),
    [modal, setModal] = useState(""),
    [finding, setFinding] = useState(null),
    [search, setSearch] = useState(""),
    [severity, setSeverity] = useState("All severities");
  const [error, setError] = useState(""),
    [revision, setRevision] = useState(0),
    [loading, setLoading] = useState(true),
    [name, setName] = useState(""),
    [saving, setSaving] = useState(false);
  useEffect(() => {
    let live = true;
    api("/projects")
      .then((a) => {
        if (live) {
          setProjects(a);
          setPid((v) => v || a[0]?.id || null);
          setLoading(false);
        }
      })
      .catch((e) => {
        if (live) {
          setError(e.message);
          setLoading(false);
        }
      });
    return () => {
      live = false;
    };
  }, []);
  useEffect(() => {
    if (!pid) return;
    let live = true;
    setLoading(true);
    api("/projects/" + pid + "/scans")
      .then((h) => {
        if (live) {
          setHistory(h);
          setSid((v) => (h.some((s) => s.id === v) ? v : h[0]?.id || null));
          if (!h.length) setLoading(false);
        }
      })
      .catch((e) => {
        if (live) {
          setError(e.message);
          setLoading(false);
        }
      });
    return () => {
      live = false;
    };
  }, [pid, revision]);
  useEffect(() => {
    if (!pid || !sid) return;
    let live = true;
    setLoading(true);
    api("/projects/" + pid + "/scans/" + sid)
      .then((s) => {
        if (live) {
          setScan(s);
          setLoading(false);
        }
      })
      .catch((e) => {
        if (live) {
          setError(e.message);
          setLoading(false);
        }
      });
    return () => {
      live = false;
    };
  }, [pid, sid, revision]);
  const project = projects.find((p) => p.id === pid);
  function selectProject(id) {
    setPid(id);
    setScan(null);
    setSid(null);
    setHistory([]);
    setTab("Overview");
    setFinding(null);
    setError("");
    setSearch("");
    setSeverity("All severities");
  }
  function showScan(id) {
    if (id !== sid) {
      setScan(null);
      setSid(id);
    }
    setTab("Overview");
    setFinding(null);
    setSearch("");
    setSeverity("All severities");
  }
  async function create(e) {
    e.preventDefault();
    setSaving(true);
    try {
      const p = await api("/projects", { name });
      setProjects([p, ...projects]);
      selectProject(p.id);
      setModal("");
      setName("");
    } catch (e) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }
  async function run(payload) {
    const r = await api("/projects/" + pid + "/scans", payload);
    showScan(r.id);
    setRevision((v) => v + 1);
    setModal("");
  }
  async function act(f, action) {
    const r = await api(
      "/projects/" + pid + "/scans/" + sid + "/findings/" + f.id,
      { action },
    );
    showScan(r.id);
    setRevision((v) => v + 1);
  }
  const rows = scan?.findings || [];
  const filtered = rows.filter(
    (f) =>
      (severity === "All severities" || f.severity === severity) &&
      [f.path, f.title, f.rule].some((s) =>
        s.toLowerCase().includes(search.toLowerCase()),
      ),
  );
  return (
    <div className="shell">
      <aside>
        <Brand />
        <div className="side-label">WORKSPACE</div>
        <nav>
          {nav.map(([n, Icon]) => (
            <button
              className={tab === n ? "selected" : ""}
              key={n}
              onClick={() => setTab(n)}
            >
              <Icon />
              {n}
            </button>
          ))}
        </nav>
        <div className="side-label side-project">
          PROJECTS
          <button
            className="small-add"
            aria-label="Create project"
            onClick={() => setModal("project")}
          >
            <Plus size={16} />
          </button>
        </div>
        <div className="project-list">
          {projects.map((p) => (
            <button
              key={p.id}
              className={p.id === pid ? "chosen" : ""}
              onClick={() => {
                if (p.id !== pid) selectProject(p.id);
              }}
            >
              <Folder size={15} />
              {p.name}
            </button>
          ))}
        </div>
        <div className="account">
          <span className="avatar">{user.name.slice(0, 1).toUpperCase()}</span>
          <span>
            {user.name}
            <small>Personal workspace</small>
          </span>
          <button
            className="icon"
            aria-label="Sign out"
            onClick={async () => {
              try {
                await api("/logout", {});
                leave();
              } catch (e) {
                setError(e.message);
              }
            }}
          >
            <LogOut size={16} />
          </button>
        </div>
      </aside>
      <main className="workspace">
        <header className="top">
          <span>
            <FolderOpen size={16} /> Workspace <ChevronRight size={13} />{" "}
            <b>{project?.name || "Projects"}</b>
          </span>
          <span className="workmark">
            <span className="signal" /> Source review
          </span>
        </header>
        <div className="canvas">
          <div className="page-head">
            <div>
              <div className="eyebrow">
                {project?.name || "PERSONAL WORKSPACE"}
              </div>
              <h1>
                {tab === "Overview"
                  ? "Scan overview"
                  : tab === "Coverage"
                    ? "Analysis coverage"
                    : tab === "History"
                      ? "Scan history"
                      : "Findings"}
              </h1>
            </div>
            <Btn
              kind="primary"
              onClick={() => setModal(pid ? "upload" : "project")}
            >
              <Plus />
              {pid ? "New scan" : "New project"}
            </Btn>
          </div>
          {error && (
            <p role="alert" className="error">
              {error} <button onClick={() => setError("")}>Dismiss</button>
            </p>
          )}
          {!pid && !loading ? (
            <div className="panel">
              <Empty icon={FolderOpen} title="Create your first project">
                <p>
                  Keep related scans, findings and reports in one workspace.
                </p>
                <Btn onClick={() => setModal("project")}>Create project</Btn>
              </Empty>
            </div>
          ) : tab === "History" ? (
            <section className="panel flush">
              <div className="panel-head">
                <h2>Project snapshots</h2>
                <span className="count">{history.length}</span>
              </div>
              {history.length ? (
                <div className="scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Scan</th>
                        <th>Created</th>
                        <th>Findings</th>
                        <th>Change vs. parent</th>
                      </tr>
                    </thead>
                    <tbody>
                      {history.map((h) => (
                        <tr key={h.id}>
                          <td>
                            <button
                              className="finding-name"
                              onClick={() => showScan(h.id)}
                            >
                              #{h.id} · {h.label}
                            </button>
                          </td>
                          <td>{date(h.created)}</td>
                          <td>{h.summary.total}</td>
                          <td>
                            {h.summary.delta
                              ? "+" +
                                h.summary.delta.added +
                                " added / " +
                                h.summary.delta.cleared +
                                " cleared"
                              : "Baseline"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <Empty title="No scan history yet" />
              )}
            </section>
          ) : !scan ? (
            <div className="panel">
              <Empty
                icon={loading ? Activity : ScanLine}
                title={
                  loading ? "Loading workspace…" : "Ready for the first scan"
                }
              >
                {!loading && (
                  <Btn onClick={() => setModal("upload")}>Add source files</Btn>
                )}
              </Empty>
            </div>
          ) : (
            <>
              {tab === "Overview" && (
                <>
                  <div className="snapshot">
                    <div className="snap-icon">
                      <ScanLine size={25} />
                    </div>
                    <div>
                      <small>SELECTED SNAPSHOT</small>
                      <strong>
                        Scan #{scan.id} <span>/</span> {scan.label}
                      </strong>
                      <p>
                        {date(scan.created)} · {Object.keys(scan.files).length}{" "}
                        source files
                      </p>
                    </div>
                    <a
                      className="btn"
                      href={
                        "/api/projects/" + pid + "/scans/" + sid + "/report.pdf"
                      }
                    >
                      <ArrowDownToLine />
                      PDF report
                    </a>
                  </div>
                  <div className="metrics">
                    {[
                      [Fingerprint, "Findings", rows.length],
                      [
                        CircleAlert,
                        "High severity",
                        rows.filter((x) => x.severity === "High").length,
                        "risk-metric",
                      ],
                      [Braces, "Files scanned", Object.keys(scan.files).length],
                      [
                        GitCompareArrows,
                        "Cleared vs. parent",
                        scan.delta?.cleared ?? "—",
                      ],
                    ].map(([Icon, label, num, className]) => (
                      <div className={className} key={label}>
                        <div>
                          <Icon size={17} />
                          <span>{label}</span>
                        </div>
                        <strong>{num}</strong>
                      </div>
                    ))}
                  </div>
                  {scan.delta && (
                    <button
                      className="comparison"
                      onClick={async () => {
                        try {
                          setChanges(
                            await api(
                              "/projects/" + pid + "/scans/" + sid + "/changes",
                            ),
                          );
                          setModal("changes");
                        } catch (e) {
                          setError(e.message);
                        }
                      }}
                    >
                      <GitCompareArrows size={16} /> Compared with scan #
                      {scan.parent} · {scan.delta.added} added ·{" "}
                      {scan.delta.cleared} cleared · {scan.delta.persistent}{" "}
                      persistent <ChevronRight size={14} />
                    </button>
                  )}
                  {(scan.warnings.length > 0 ||
                    Object.values(scan.engines).some(
                      (x) => x === "failed" || x === "not installed",
                    )) && (
                    <button
                      className="coverage-note"
                      onClick={() => setTab("Coverage")}
                    >
                      <CircleAlert size={16} /> Some checks were skipped or had
                      limited coverage. View details <ArrowRight size={14} />
                    </button>
                  )}
                </>
              )}
              {tab === "Coverage" ? (
                <Coverage scan={scan} />
              ) : (
                <section className="panel flush">
                  <div className="panel-head">
                    <h2>
                      {tab === "Overview" ? "Review queue" : "All findings"}{" "}
                      <span className="count">
                        {tab === "Overview" ? rows.length : filtered.length}
                      </span>
                    </h2>
                    {tab === "Overview" ? (
                      <button
                        className="link"
                        onClick={() => setTab("Findings")}
                      >
                        View all <ArrowRight size={14} />
                      </button>
                    ) : (
                      <Btn onClick={() => setModal("edit")}>
                        <Code2 />
                        Edit source
                      </Btn>
                    )}
                  </div>
                  {tab === "Findings" && (
                    <div className="filters">
                      <label>
                        <Search size={15} />
                        <input
                          placeholder="Search file, rule or finding"
                          aria-label="Search findings"
                          value={search}
                          onChange={(e) => setSearch(e.target.value)}
                        />
                      </label>
                      <select
                        value={severity}
                        aria-label="Filter severity"
                        onChange={(e) => setSeverity(e.target.value)}
                      >
                        {[
                          "All severities",
                          "High",
                          "Medium",
                          "Low",
                          "Review",
                        ].map((s) => (
                          <option key={s}>{s}</option>
                        ))}
                      </select>
                    </div>
                  )}
                  <FindingTable
                    scan={scan}
                    rows={tab === "Overview" ? rows.slice(0, 5) : filtered}
                    onOpen={setFinding}
                  />
                </section>
              )}
              {tab === "Overview" && (
                <div className="two">
                  <section className="panel">
                    <div className="panel-head plain">
                      <h2>Source files</h2>
                      <a
                        className="link"
                        href={
                          "/api/projects/" +
                          pid +
                          "/scans/" +
                          sid +
                          "/source.zip"
                        }
                        aria-label="Download snapshot source"
                      >
                        <ArrowDownToLine size={14} /> ZIP
                      </a>
                      <button className="link" onClick={() => setModal("edit")}>
                        Edit & rescan <ArrowRight size={14} />
                      </button>
                    </div>
                    {Object.keys(scan.files).map((path) => (
                      <div className="file-row" key={path}>
                        <FileCode2 size={16} />
                        <span>{path}</span>
                        <small>{path.endsWith(".py") ? "PY" : "JS"}</small>
                      </div>
                    ))}
                  </section>
                  <section className="panel dark-card">
                    <div className="eyebrow">
                      <Radar size={15} /> DETECTOR COVERAGE
                    </div>
                    <h2>Scan evidence</h2>
                    <p>
                      {
                        Object.entries(scan.engines).filter(
                          ([k, v]) => v === "ran",
                        ).length
                      }{" "}
                      static engines ran on this snapshot. Inspect parser
                      warnings and classifier evaluation.
                    </p>
                    <button className="link" onClick={() => setTab("Coverage")}>
                      View coverage <ArrowRight size={14} />
                    </button>
                  </section>
                </div>
              )}
            </>
          )}
        </div>
      </main>
      {modal === "project" && (
        <Modal title="Create project" close={() => setModal("")}>
          <form onSubmit={create}>
            <label>
              Project name
              <input
                autoFocus
                value={name}
                maxLength={100}
                required
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            <Btn kind="primary full" disabled={saving}>
              Create project
            </Btn>
          </form>
        </Modal>
      )}
      {modal === "changes" && changes && (
        <Modal
          title={"Changes since scan #" + changes.parent}
          close={() => setModal("")}
          wide
        >
          <div className="inspect">
            {["added", "cleared"].map((group) => (
              <section key={group}>
                <h3 className="cap">
                  {group} ({changes[group].length})
                </h3>
                {changes[group].length ? (
                  changes[group].map((f, i) => (
                    <div className="file-row" key={i}>
                      <Badge value={f.severity} />
                      <span>
                        {f.title} · {f.path}:{f.line}
                      </span>
                    </div>
                  ))
                ) : (
                  <p>No findings in this group.</p>
                )}
              </section>
            ))}
          </div>
        </Modal>
      )}
      {(modal === "edit" || modal === "upload") && (
        <UploadForm
          close={() => setModal("")}
          edit={modal === "edit" ? scan : null}
          run={run}
        />
      )}
      {finding && scan && (
        <Inspector
          finding={finding}
          scan={scan}
          close={() => setFinding(null)}
          act={act}
        />
      )}
    </div>
  );
}

export { Workspace };
