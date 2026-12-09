"""Repository sources for ingestion (design doc 4.6.3).

Two ways to get a repository: a shallow `git clone` of a GitLab URL, or an uploaded zip.
Both end as a directory that `walk_repo` filters into `.md` and `.pdf` files.
All functions here are blocking. Call them in the threadpool from async code.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from pypdf import PdfReader

from .url_safety import check_repo_url

MAX_FILES = 500
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 300
MAX_ZIP_ENTRIES = 2000
MAX_ZIP_BYTES = 100 * 1024 * 1024
CLONE_TIMEOUT_SECONDS = 120
MAX_ERROR_CHARS = 500

SKIPPED_DIRS = {
    "node_modules",
    "vendor",
    "__MACOSX",
}  # __MACOSX: junk in zips made on a Mac
_LFS_PREFIX = b"version https://git-lfs"


class IngestionSourceError(Exception):
    """The source cannot be ingested. The message is safe to store (no token)."""


@dataclass(frozen=True)
class RepoFile:
    path: str  # forward slashes, relative to the repository or zip root
    kind: str  # "markdown" or "pdf"
    abs_path: Path


def scrub_secret(text: str, secret: str) -> str:
    """Replace the secret by `***` and cut the text to 500 characters."""
    if secret:
        text = text.replace(secret, "***")
    # Also hide any other `user:password@` part of a URL.
    text = re.sub(r"(https?://)[^/\s@]+@", r"\1***@", text)
    return text[:MAX_ERROR_CHARS]


def build_clone_url(url: str, token: str) -> str:
    """`https://oauth2:{token}@{host}/{path}.git`; no credentials if the token is empty."""
    parts = urlsplit(url.strip())
    host = parts.netloc
    path = parts.path.rstrip("/")
    if path.endswith(".git"):
        path = path[: -len(".git")]
    credentials = f"oauth2:{token}@" if token else ""
    return f"https://{credentials}{host}{path}.git"


def clone_repo(
    url: str, token: str, timeout: int = CLONE_TIMEOUT_SECONDS
) -> tuple[Path, str]:
    """Shallow-clone a repository. Returns `(directory, HEAD sha)`.

    The caller deletes the directory. On failure it is deleted here.
    """
    check_repo_url(url)
    tmpdir = Path(tempfile.mkdtemp(prefix="repo-"))
    target = tmpdir  # git clones into an existing empty directory
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        try:
            proc = subprocess.run(
                [
                    "git",
                    "clone",
                    "--depth",
                    "1",
                    build_clone_url(url, token),
                    str(target),
                ],
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
            )
        except subprocess.TimeoutExpired as exc:
            raise IngestionSourceError(
                f"git clone timed out after {timeout} s"
            ) from exc
        if proc.returncode != 0:
            raise IngestionSourceError(
                "git clone failed: " + scrub_secret(proc.stderr.strip(), token)
            )
        head = subprocess.run(
            ["git", "-C", str(target), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if head.returncode != 0:
            raise IngestionSourceError("Cannot read the HEAD commit")
        return target, head.stdout.strip()
    except BaseException:
        shutil.rmtree(tmpdir, ignore_errors=True)
        raise


def _is_lfs_pointer(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            return f.read(len(_LFS_PREFIX)) == _LFS_PREFIX
    except OSError:
        return False


def walk_repo(root: Path) -> tuple[list[RepoFile], list[str]]:
    """Find the `.md` and `.pdf` files under `root`.

    Skips `.git`, every directory that starts with `.`, `node_modules` and `vendor`;
    skips a file larger than 5 MB and a Git LFS pointer file. More than 500 kept files
    raises `IngestionSourceError("Too many files")`. Returns `(files, notes)` where
    `notes` lists the skipped files, for the ingestion `error` field.
    """
    files: list[RepoFile] = []
    notes: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if not d.startswith(".") and d not in SKIPPED_DIRS
        )
        for name in sorted(filenames):
            ext = os.path.splitext(name)[1].lower()
            if ext not in (".md", ".pdf") or name.startswith("._"):  # ._x: AppleDouble
                continue
            full = Path(dirpath) / name
            rel = full.relative_to(root).as_posix()
            if full.is_symlink():
                continue
            if full.stat().st_size > MAX_FILE_BYTES:
                notes.append(f"{rel}: skipped (larger than 5 MB)")
                continue
            if _is_lfs_pointer(full):
                notes.append(f"{rel}: skipped (Git LFS pointer)")
                continue
            files.append(RepoFile(rel, "markdown" if ext == ".md" else "pdf", full))
            if len(files) > MAX_FILES:
                raise IngestionSourceError("Too many files")
    return files, notes


def extract_zip(path: Path, dest: Path) -> None:
    """Extract a zip into `dest` safely.

    Rejects an absolute path, `..`, a symbolic link, more than 2000 entries and more than
    100 MB uncompressed. A backslash in an entry name becomes `/`. No top-level folder is
    removed.
    """
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise IngestionSourceError("Not a valid zip file") from exc
    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise IngestionSourceError("Too many entries in the zip")
        if sum(i.file_size for i in infos) > MAX_ZIP_BYTES:
            raise IngestionSourceError("The zip is too large when uncompressed")

        dest = dest.resolve()
        planned: list[tuple[zipfile.ZipInfo, Path]] = []
        for info in infos:
            name = info.filename.replace("\\", "/")
            if stat.S_ISLNK(info.external_attr >> 16):
                raise IngestionSourceError(f"Symbolic link in the zip: {name}")
            posix = PurePosixPath(name)
            if (
                posix.is_absolute()
                or re.match(r"^[A-Za-z]:", name)
                or ".." in posix.parts
            ):
                raise IngestionSourceError(f"Unsafe path in the zip: {name}")
            target = (dest / posix).resolve()
            if dest != target and dest not in target.parents:
                raise IngestionSourceError(f"Unsafe path in the zip: {name}")
            planned.append((info, target))

        try:
            for info, target in planned:
                if info.is_dir() or info.filename.replace("\\", "/").endswith("/"):
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as src, target.open("wb") as out:
                    shutil.copyfileobj(src, out)
        except OSError as exc:
            # A file and a folder with the same name, for example. Don't show the server path.
            raise IngestionSourceError("The zip has conflicting file names") from exc


def read_pdf_pages(path: Path) -> list[str]:
    """The text of each page, in order. A PDF of more than 300 pages raises
    `IngestionSourceError`; the caller skips the file and lists it in `error`."""
    try:
        reader = PdfReader(str(path))
        if len(reader.pages) > MAX_PDF_PAGES:
            raise IngestionSourceError(f"more than {MAX_PDF_PAGES} pages")
        return [page.extract_text() or "" for page in reader.pages]
    except IngestionSourceError:
        raise
    except Exception as exc:  # pypdf raises many error types on a bad file
        raise IngestionSourceError(f"cannot read the PDF: {exc}") from exc
