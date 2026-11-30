import base64
import binascii
import io
import re
import stat
import zipfile
from pathlib import PurePosixPath
from urllib.parse import quote

import httpx
from fastapi import HTTPException

EXTENSIONS = (".py", ".js", ".mjs", ".cjs")
IGNORED = {"node_modules", "dist", "build", "vendor", "__pycache__", "venv", "coverage"}
MAX_FILES, MAX_SOURCE, MAX_FILE, MAX_ARCHIVE = 80, 512_000, 128_000, 2_000_000


def check_files(files):
    if not 1 <= len(files) <= MAX_FILES:
        raise HTTPException(422, "Choose between 1 and 80 Python or JavaScript files.")
    size = 0
    for path, source in files.items():
        if (
            len(path) > 240
            or path.startswith("/")
            or "\\" in path
            or ":" in path
            or any(x in ("", ".", "..") for x in path.split("/"))
            or any(ord(c) < 32 for c in path)
        ):
            raise HTTPException(
                422, "Source paths must be relative and contain ordinary file names."
            )
        if not path.endswith(EXTENSIONS):
            raise HTTPException(422, "Supported formats are .py, .js, .cjs and .mjs.")
        try:
            length = len(source.encode("utf-8"))
        except UnicodeEncodeError:
            raise HTTPException(422, "Source must be valid UTF-8.")
        if length > MAX_FILE or "\x00" in source or len(source.splitlines()) > 5000:
            raise HTTPException(
                422, "Each file must be UTF-8 text, at most 128 KB and 5,000 lines."
            )
        size += length
    if size > MAX_SOURCE:
        raise HTTPException(422, "Combined source exceeds 512 KB.")
    return files


def unpack(data, strip_root=False):
    if len(data) > MAX_ARCHIVE:
        raise HTTPException(413, "ZIP exceeds the 2 MB limit.")
    files, skipped, total = {}, 0, 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > 4000:
                raise HTTPException(413, "Archive contains too many entries.")
            for entry in entries:
                if entry.is_dir():
                    continue
                path = entry.filename
                if strip_root:
                    path = path.partition("/")[2]
                if not path.endswith(EXTENSIONS) or any(
                    p.startswith(".") or p in IGNORED for p in PurePosixPath(path).parts
                ):
                    skipped += 1
                    continue
                if stat.S_ISLNK(entry.external_attr >> 16) or entry.flag_bits & 1:
                    raise HTTPException(
                        422, "Linked and encrypted source entries are unsupported."
                    )
                total += entry.file_size
                if (
                    total > MAX_SOURCE
                    or entry.file_size > MAX_FILE
                    or len(files) >= MAX_FILES
                ):
                    raise HTTPException(
                        413, "Extracted source exceeds the project limits."
                    )
                if path in files:
                    raise HTTPException(422, "Archive contains duplicate source paths.")
                files[path] = archive.read(entry).decode("utf-8-sig")
    except (
        zipfile.BadZipFile,
        UnicodeError,
        NotImplementedError,
        RuntimeError,
        OSError,
    ) as e:
        raise HTTPException(422, "Unable to read this UTF-8 source archive.") from e
    return check_files(files), skipped


def from_zip(encoded):
    try:
        return unpack(base64.b64decode(encoded, validate=True))
    except (ValueError, binascii.Error) as e:
        raise HTTPException(422, "Invalid ZIP encoding.") from e


def from_github(repository, branch):
    if (
        not re.fullmatch(
            r"[A-Za-z0-9][\w.-]{0,38}/[A-Za-z0-9_][\w.-]{0,99}", repository
        )
        or not re.fullmatch(r"[A-Za-z0-9_][\w./-]{0,150}", branch)
        or ".." in branch
    ):
        raise HTTPException(
            422, "Enter a public GitHub owner/repository and a branch name."
        )
    url = f"https://codeload.github.com/{repository}/zip/refs/heads/{quote(branch, safe='/')}"
    try:
        data = bytearray()
        with httpx.stream("GET", url, timeout=12, follow_redirects=False) as resp:
            resp.raise_for_status()
            for chunk in resp.iter_bytes(chunk_size=65536):
                data.extend(chunk)
                if len(data) > MAX_ARCHIVE:
                    raise HTTPException(
                        413,
                        "Repository archive exceeds 2 MB. Upload selected source files.",
                    )
    except httpx.HTTPError as e:
        raise HTTPException(
            422,
            "Could not fetch this public GitHub branch. Check the name or upload a ZIP.",
        ) from e
    return unpack(bytes(data), strip_root=True)
