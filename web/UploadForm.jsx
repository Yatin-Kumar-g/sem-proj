import React, { useState } from "react";
import { LoaderCircle, ScanLine, Upload } from "lucide-react";
import { Btn, Modal } from "./common.jsx";

function UploadForm({ run, close, edit }) {
  const [mode, setMode] = useState(edit ? "Edit source" : "Files"),
    [fileList, setFileList] = useState([]),
    [repo, setRepo] = useState(""),
    [branch, setBranch] = useState("main");
  const [sources, setSources] = useState(edit?.files || {}),
    [path, setPath] = useState(Object.keys(edit?.files || {})[0]);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      let payload;
      if (mode === "GitHub")
        payload = {
          repository: repo
            .trim()
            .replace(/^https:\/\/github\.com\//, "")
            .replace(/\/$/, "")
            .replace(/\.git$/, ""),
          branch,
        };
      else if (mode === "Edit source")
        payload = { files: sources, parent: edit.id };
      else if (mode === "ZIP") {
        if (!fileList[0] || fileList[0].size > 2000000)
          throw Error("Choose a ZIP up to 2 MB.");
        const encoded = await new Promise((ok, no) => {
          const r = new FileReader();
          r.onload = () => ok(r.result.split(",")[1]);
          r.onerror = no;
          r.readAsDataURL(fileList[0]);
        });
        payload = { archive: encoded };
      } else {
        if (!fileList.length) throw Error("Choose at least one source file.");
        if (
          fileList.length > 80 ||
          fileList.some((f) => f.size > 128000) ||
          fileList.reduce((n, f) => n + f.size, 0) > 512000
        )
          throw Error(
            "Select up to 80 source files, 128 KB each and 512 KB total.",
          );
        if (new Set(fileList.map((f) => f.name)).size !== fileList.length)
          throw Error(
            "Use ZIP to preserve folders for files with the same name.",
          );
        const pairs = await Promise.all(
          fileList.map(async (f) => [
            f.name,
            new TextDecoder("utf-8", { fatal: true }).decode(
              await f.arrayBuffer(),
            ),
          ]),
        );
        payload = { files: Object.fromEntries(pairs) };
      }
      await run(payload);
    } catch (e) {
      setError(e.message || "Could not read the source.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title={edit ? "Edit and rescan" : "New scan"}
      close={() => !busy && close()}
      wide={!!edit}
    >
      <form onSubmit={submit}>
        {!edit && (
          <div className="tabs">
            {["Files", "ZIP", "GitHub"].map((x) => (
              <button
                key={x}
                disabled={busy}
                onClick={() => {
                  setMode(x);
                  setFileList([]);
                  setError("");
                }}
                className={mode === x ? "active" : ""}
                type="button"
              >
                {x}
              </button>
            ))}
          </div>
        )}
        {mode === "Edit source" ? (
          <>
            <label>
              Source file
              <select value={path} onChange={(e) => setPath(e.target.value)}>
                {Object.keys(sources).map((p) => (
                  <option key={p}>{p}</option>
                ))}
              </select>
            </label>
            <label>
              Source
              <textarea
                spellCheck="false"
                value={sources[path]}
                onChange={(e) =>
                  setSources({ ...sources, [path]: e.target.value })
                }
              />
            </label>
          </>
        ) : mode === "GitHub" ? (
          <>
            <label>
              Public GitHub repository
              <input
                required
                placeholder="owner/repository"
                value={repo}
                onChange={(e) => setRepo(e.target.value)}
              />
            </label>
            <label>
              Branch
              <input
                value={branch}
                required
                onChange={(e) => setBranch(e.target.value)}
              />
            </label>
          </>
        ) : (
          <label className="upload">
            <Upload />
            <strong>
              {mode === "ZIP"
                ? "Choose a source archive"
                : "Choose source files"}
            </strong>
            <span>
              {mode === "ZIP" ? "ZIP up to 2 MB" : ".py, .js, .mjs and .cjs"}
            </span>
            <input
              key={mode}
              aria-label="Source upload"
              type="file"
              multiple={mode === "Files"}
              accept={mode === "ZIP" ? ".zip" : ".py,.js,.mjs,.cjs"}
              onChange={(e) => setFileList([...e.target.files])}
              required
            />
          </label>
        )}
        <p className="note">
          {edit
            ? "The edited snapshot will be compared with this scan."
            : "Each scan takes a complete snapshot. Use ZIP to preserve directory paths."}
        </p>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <Btn kind="primary full" disabled={busy}>
          {busy ? <LoaderCircle className="spin" /> : <ScanLine />}
          {busy ? "Analyzing source…" : "Run scan"}
        </Btn>
      </form>
    </Modal>
  );
}

export { UploadForm };
