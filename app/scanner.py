"""Scan bounded, in-memory source snapshots. External tools receive inert copies."""

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

from ml.train import predict

ROOT = Path(__file__).resolve().parents[1]
MODEL = json.loads((ROOT / "ml/model.json").read_text())
# Title, severity, CWE, explanation, review guidance.
RULES = {
    "NF101": (
        "TLS verification disabled",
        "High",
        "CWE-295",
        "The HTTP client skips certificate verification for this request.",
        "Enable certificate verification. Configure a trusted CA bundle for private services.",
    ),
    "NF102": (
        "Dynamic code evaluation",
        "High",
        "CWE-95",
        "This call interprets a value as executable code.",
        "Replace evaluation with explicit operations or parse the expected data format.",
    ),
    "NF103": (
        "SQL built from expressions",
        "High",
        "CWE-89",
        "The query text is assembled in the call. Review the origin of each value.",
        "Use the database driver's parameter placeholders and pass values separately.",
    ),
    "NF104": (
        "Shell processing enabled",
        "High",
        "CWE-78",
        "Shell processing changes how arguments are interpreted.",
        "Pass a list of arguments and use shell=False. Check allowed commands and arguments.",
    ),
    "NF105": (
        "Credential-like literal",
        "Medium",
        "CWE-798",
        "A credential-named variable is assigned a nonempty string literal.",
        "Read the value from a secret store or environment variable. Rotate any real exposed credential.",
    ),
    "NF106": (
        "Pickle deserialization",
        "High",
        "CWE-502",
        "Pickle input can influence which Python objects are constructed.",
        "Use a data-only format such as JSON and validate its structure.",
    ),
    "NF201": (
        "Dynamic HTML assignment",
        "High",
        "CWE-79",
        "A dynamic value is assigned to an HTML parsing property.",
        "Use textContent when the intended output is plain text. Review formatting changes.",
    ),
    "NF202": (
        "Document stream write",
        "Medium",
        "CWE-79",
        "The browser interprets document.write input as markup.",
        "Construct DOM elements and set textContent for text.",
    ),
    "ML001": (
        "Model review candidate",
        "Review",
        "Unassigned",
        "This line resembles review examples in the training corpus.",
        "Inspect the surrounding code and input boundaries before assigning a security category.",
    ),
}
BANDIT_MAP = {
    "B501": "NF101",
    "B307": "NF102",
    "B608": "NF103",
    "B105": "NF105",
    "B301": "NF106",
}
SUBPROCESS_CALLS = {
    "subprocess." + x for x in ("run", "call", "Popen", "check_call", "check_output")
}
SENSITIVE = re.compile(r"(?:password|passwd|api_key|secret_key|access_token)$", re.I)


def python_hits(source):
    tree = ast.parse(source)
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            aliases.update({a.asname or a.name: a.name for a in node.names})
        elif isinstance(node, ast.ImportFrom) and node.module:
            aliases.update(
                {a.asname or a.name: node.module + "." + a.name for a in node.names}
            )
    for node in ast.walk(tree):
        rule = patch = None
        if isinstance(node, ast.Call):
            name = ast.unparse(node.func)
            root, dot, tail = name.partition(".")
            name = aliases.get(root, root) + dot + tail
            if name in ("eval", "exec", "builtins.eval", "builtins.exec"):
                rule = "NF102"
            elif name in ("pickle.load", "pickle.loads"):
                rule = "NF106"
            elif (
                name.endswith((".execute", ".executemany"))
                and node.args
                and isinstance(node.args[0], (ast.JoinedStr, ast.BinOp))
            ):
                rule = "NF103"
            for kw in node.keywords:
                if (
                    kw.arg == "verify"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is False
                    and name.startswith(("requests.", "httpx."))
                ):
                    rule = "NF101"
                    line = source.splitlines()[kw.value.lineno - 1]
                    col = len(line.encode()[: kw.value.col_offset].decode())
                    patch = {
                        "line": kw.value.lineno,
                        "column": col,
                        "old": "False",
                        "new": "True",
                    }
                if (
                    name in SUBPROCESS_CALLS
                    and kw.arg == "shell"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is True
                ):
                    rule = "NF104"
        elif (
            isinstance(node, (ast.Assign, ast.AnnAssign))
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
            and node.value.value
        ):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and SENSITIVE.search(t.id) for t in targets):
                rule = "NF105"
        if rule:
            yield {
                "rule": rule,
                "line": node.lineno,
                "end": node.end_lineno,
                "patch": patch,
            }


def scan(files):
    findings, warnings, engines = [], [], {}
    index = {}
    js = {p: s for p, s in files.items() if not p.endswith(".py")}
    has_python = len(js) < len(files)

    def record(path, hit, engine, details=None):
        rule, line = hit["rule"], hit["line"]
        lines = files[path].splitlines()
        if not 1 <= line <= len(lines):
            return
        key = (path, line, rule)
        if key in index:
            if engine not in index[key]["engines"]:
                index[key]["engines"].append(engine)
            return
        title, severity, cwe, reason, fix = details or RULES[rule]
        source_line = lines[line - 1].strip()
        score = predict(MODEL, source_line[:1600])
        # Include normalized evidence, then compare multisets to preserve duplicate occurrences.
        fp = hashlib.sha256(json.dumps([path, rule, source_line]).encode()).hexdigest()[
            :24
        ]
        finding = dict(
            path=path,
            line=line,
            end=hit.get("end") or line,
            rule=rule,
            title=title,
            severity=severity,
            cwe=cwe,
            reason=reason,
            fix=fix,
            engines=[engine],
            score=score,
            patch=hit.get("patch"),
            fingerprint=fp,
        )
        index[key] = finding
        findings.append(finding)

    for path, source in files.items():
        if path.endswith(".py"):
            try:
                for hit in python_hits(source):
                    record(path, hit, "Python AST")
            except (SyntaxError, ValueError, RecursionError) as e:
                warnings.append(
                    f"{path}: Python parsing incomplete ({getattr(e, 'msg', type(e).__name__)})."
                )
    engines["Python AST"] = "ran" if has_python else "no matching files"
    if js:
        try:
            parsed = subprocess.run(
                ["node", "--max-old-space-size=128", str(ROOT / "app/jsparse.mjs")],
                input=json.dumps(js),
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
            )
            for path, result in json.loads(parsed.stdout).items():
                if "error" in result:
                    warnings.append(
                        f"{path}: JavaScript parsing incomplete ({result['error']})."
                    )
                for hit in result.get("hits", []):
                    if hit.get("property") == "innerHTML":
                        # Acorn columns count UTF-16 code units.
                        row = files[path].splitlines()[hit["line"] - 1]
                        column = len(
                            row.encode("utf-16-le")[: 2 * hit["column"]].decode(
                                "utf-16-le"
                            )
                        )
                        hit["patch"] = dict(
                            line=hit["line"],
                            column=column,
                            old="innerHTML",
                            new="textContent",
                        )
                    record(path, hit, "Acorn AST")
            engines["Acorn AST"] = "ran"
        except (OSError, subprocess.SubprocessError, ValueError):
            engines["Acorn AST"] = "failed"
            warnings.append(
                "JavaScript parser unavailable. Run npm ci and check Node.js."
            )
    else:
        engines["Acorn AST"] = "no matching files"

    with tempfile.TemporaryDirectory(prefix="neuralforge-") as folder:
        work = Path(folder)
        mapping = {}
        for i, (path, source) in enumerate(files.items()):
            name = f"source_{i}" + (".py" if path.endswith(".py") else ".js")
            (work / name).write_text(source, encoding="utf-8")
            mapping[name] = path
        for engine in ("Bandit", "Semgrep"):
            if engine == "Bandit" and not has_python:
                engines[engine] = "no matching files"
                continue
            exe = shutil.which(engine.lower()) or str(
                Path(sys.executable).parent / engine.lower()
            )
            if not Path(exe).is_file():
                engines[engine] = "not installed"
                continue
            if engine == "Bandit":
                args = [
                    "-q",
                    "-f",
                    "json",
                    "-r",
                    ".",
                    "--ignore-nosec",
                    "-t",
                    ",".join([*BANDIT_MAP, "B506", "B324"]),
                ]
            else:
                args = [
                    "scan",
                    "--config",
                    str(ROOT / "rules/local.yml"),
                    "--json",
                    "--metrics=off",
                    "--disable-version-check",
                    "--no-git-ignore",
                    "--jobs",
                    "1",
                    ".",
                ]
            try:
                proc = subprocess.run(
                    [exe, *args],
                    cwd=work,
                    text=True,
                    encoding="utf-8",
                    capture_output=True,
                    timeout=35,
                    env={**os.environ, "SEMGREP_SEND_METRICS": "off"},
                )
                if proc.returncode not in ((0, 1) if engine == "Bandit" else (0,)):
                    raise ValueError("scanner exited early")
                report = json.loads(proc.stdout)
                engines[engine] = "ran"
                if report.get("errors"):
                    warnings.append(f"{engine} reported partial file coverage.")
                for item in report["results"]:
                    if engine == "Bandit":
                        code = item["test_id"]
                        path = mapping[Path(item["filename"]).name]
                        rule = BANDIT_MAP.get(code, code)
                        info = (
                            item["test_name"].replace("_", " ").capitalize(),
                            item["issue_severity"].title(),
                            "CWE-" + str(item.get("issue_cwe", {}).get("id", "?")),
                            item["issue_text"],
                            "Review this operation and select a safer API appropriate for its inputs.",
                        )
                        record(
                            path,
                            dict(rule=rule, line=item["line_number"]),
                            engine,
                            RULES.get(rule, info),
                        )
                    else:
                        path = mapping[Path(item["path"]).name]
                        record(
                            path,
                            dict(
                                rule="SG201",
                                line=item["start"]["line"],
                                end=item["end"]["line"],
                            ),
                            engine,
                            (
                                "HTML insertion",
                                "Medium",
                                "CWE-79",
                                item["extra"]["message"],
                                "Create a text node for untrusted text.",
                            ),
                        )
            except (OSError, subprocess.SubprocessError, ValueError, KeyError):
                engines[engine] = "failed"
                warnings.append(f"{engine} could not finish this scan.")
    located = {(f["path"], f["line"]) for f in findings}
    for path, source in files.items():
        for n, line in enumerate(source.splitlines(), 1):
            code = line.strip()
            if (
                (path, n) in located
                or not code
                or code.startswith(("#", "//", "/*", "*"))
            ):
                continue
            if "(" in code or "=" in code:
                if predict(MODEL, code[:1600]) >= 0.95:
                    record(path, dict(rule="ML001", line=n), "Naive Bayes")
    engines["Naive Bayes"] = MODEL["version"]
    rank = ["High", "Medium", "Low", "Review"]
    findings.sort(
        key=lambda f: (rank.index(f["severity"]), f["path"], f["line"], f["rule"])
    )
    for i, f in enumerate(findings):
        f["id"] = i + 1
    return {
        "findings": findings,
        "warnings": warnings,
        "engines": engines,
        "model": MODEL["version"],
        "evaluation": MODEL["evaluation"],
    }


def compare(before, after):
    old = Counter(f["fingerprint"] for f in before)
    new = Counter(f["fingerprint"] for f in after)
    return {
        "added": sum((new - old).values()),
        "cleared": sum((old - new).values()),
        "persistent": sum((old & new).values()),
    }
