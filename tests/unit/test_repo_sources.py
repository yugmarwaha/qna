"""Unit tests for services/repo_sources.py (design 4.6.3). No network."""

import stat
import zipfile

import pytest
from pypdf import PdfWriter

from app.services import repo_sources
from app.services.repo_sources import IngestionSourceError


def write(path, content=b"x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode())


# ---------------------------------------------------------------------------
# walk_repo
# ---------------------------------------------------------------------------


def test_walk_keeps_md_and_pdf_case_insensitive(tmp_path):
    write(tmp_path / "README.MD")
    write(tmp_path / "docs/guide.md")
    write(tmp_path / "docs/Paper.PDF")
    write(tmp_path / "main.py")
    files, notes = repo_sources.walk_repo(tmp_path)
    assert {(f.path, f.kind) for f in files} == {
        ("README.MD", "markdown"),
        ("docs/guide.md", "markdown"),
        ("docs/Paper.PDF", "pdf"),
    }
    assert notes == []


def test_walk_skips_hidden_and_vendor_dirs(tmp_path):
    for d in (
        ".git",
        ".github",
        "node_modules",
        "vendor",
        "a/.hidden",
        "a/node_modules",
    ):
        write(tmp_path / d / "x.md")
    write(tmp_path / "a/keep.md")
    files, _ = repo_sources.walk_repo(tmp_path)
    assert [f.path for f in files] == ["a/keep.md"]


def test_walk_skips_large_file_and_lfs_pointer(tmp_path, monkeypatch):
    monkeypatch.setattr(repo_sources, "MAX_FILE_BYTES", 10)
    write(tmp_path / "big.md", b"x" * 11)
    write(tmp_path / "ok.md", b"x" * 10)
    files, notes = repo_sources.walk_repo(tmp_path)
    assert [f.path for f in files] == ["ok.md"]
    assert notes == ["big.md: skipped (larger than 5 MB)"]


def test_walk_skips_lfs_pointer(tmp_path):
    write(tmp_path / "doc.pdf", b"version https://git-lfs.github.com/spec/v1\noid x\n")
    write(tmp_path / "real.md", "hello")
    files, notes = repo_sources.walk_repo(tmp_path)
    assert [f.path for f in files] == ["real.md"]
    assert "Git LFS" in notes[0]


def test_walk_too_many_files(tmp_path, monkeypatch):
    monkeypatch.setattr(repo_sources, "MAX_FILES", 3)
    for i in range(4):
        write(tmp_path / f"f{i}.md")
    with pytest.raises(IngestionSourceError, match="Too many files"):
        repo_sources.walk_repo(tmp_path)


def test_walk_allows_exactly_max_files(tmp_path, monkeypatch):
    monkeypatch.setattr(repo_sources, "MAX_FILES", 3)
    for i in range(3):
        write(tmp_path / f"f{i}.md")
    files, _ = repo_sources.walk_repo(tmp_path)
    assert len(files) == 3


# ---------------------------------------------------------------------------
# clone URL and secret scrubbing
# ---------------------------------------------------------------------------


def test_build_clone_url_with_token():
    url = repo_sources.build_clone_url("https://gitlab.example.com/a/b/", "tok")
    assert url == "https://oauth2:tok@gitlab.example.com/a/b.git"


def test_build_clone_url_strips_dot_git_and_no_token():
    url = repo_sources.build_clone_url("https://gitlab.example.com/a/b.git", "")
    assert url == "https://gitlab.example.com/a/b.git"


def test_scrub_secret_replaces_token_and_truncates():
    text = "fatal: https://oauth2:s3cret@host/x.git failed " + "z" * 600
    out = repo_sources.scrub_secret(text, "s3cret")
    assert "s3cret" not in out
    assert "***" in out
    assert len(out) <= 500


def test_clone_checks_url_first(monkeypatch):
    def reject(url):
        raise ValueError("bad host")

    monkeypatch.setattr(repo_sources, "check_repo_url", reject)
    monkeypatch.setattr(
        repo_sources.subprocess,
        "run",
        lambda *a, **k: pytest.fail("git must not run for a rejected URL"),
    )
    with pytest.raises(ValueError, match="bad host"):
        repo_sources.clone_repo("https://evil.example/x", "tok")


def test_clone_failure_scrubs_token_and_cleans_up(monkeypatch, tmp_path):
    monkeypatch.setattr(repo_sources, "check_repo_url", lambda url: None)
    monkeypatch.setattr(
        repo_sources.tempfile, "mkdtemp", lambda prefix: str(tmp_path / "t")
    )
    (tmp_path / "t").mkdir()

    class Result:
        returncode = 128
        stdout = ""
        stderr = "fatal: could not read https://oauth2:tok123@h/x.git"

    monkeypatch.setattr(repo_sources.subprocess, "run", lambda *a, **k: Result())
    with pytest.raises(IngestionSourceError) as err:
        repo_sources.clone_repo("https://h/x", "tok123")
    assert "tok123" not in str(err.value)
    assert not (tmp_path / "t").exists()


# ---------------------------------------------------------------------------
# extract_zip
# ---------------------------------------------------------------------------


def make_zip(path, entries):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in entries:
            z.writestr(name, data)
    return path


def test_extract_zip_writes_files_and_keeps_top_folder(tmp_path):
    z = make_zip(tmp_path / "a.zip", [("top/docs/a.md", "hi"), ("b.md", "yo")])
    dest = tmp_path / "out"
    dest.mkdir()
    repo_sources.extract_zip(z, dest)
    assert (dest / "top/docs/a.md").read_text() == "hi"
    assert (dest / "b.md").read_text() == "yo"


def test_extract_zip_backslash_becomes_slash(tmp_path):
    z = make_zip(tmp_path / "a.zip", [("dir\\a.md", "hi")])
    dest = tmp_path / "out"
    dest.mkdir()
    repo_sources.extract_zip(z, dest)
    assert (dest / "dir/a.md").exists()


@pytest.mark.parametrize(
    "name", ["../evil.md", "a/../../evil.md", "/abs.md", "C:/x.md"]
)
def test_extract_zip_rejects_unsafe_paths(tmp_path, name):
    z = make_zip(tmp_path / "a.zip", [(name, "x")])
    dest = tmp_path / "out"
    dest.mkdir()
    with pytest.raises(IngestionSourceError):
        repo_sources.extract_zip(z, dest)
    assert not (tmp_path / "evil.md").exists()


def test_extract_zip_rejects_symlink(tmp_path):
    z = tmp_path / "a.zip"
    with zipfile.ZipFile(z, "w") as zf:
        info = zipfile.ZipInfo("link.md")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(info, "/etc/passwd")
    dest = tmp_path / "out"
    dest.mkdir()
    with pytest.raises(IngestionSourceError, match="Symbolic link"):
        repo_sources.extract_zip(z, dest)


def test_extract_zip_entry_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(repo_sources, "MAX_ZIP_ENTRIES", 2)
    z = make_zip(tmp_path / "a.zip", [(f"{i}.md", "x") for i in range(3)])
    dest = tmp_path / "out"
    dest.mkdir()
    with pytest.raises(IngestionSourceError, match="Too many entries"):
        repo_sources.extract_zip(z, dest)


def test_extract_zip_size_limit_keeps_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(repo_sources, "MAX_ZIP_BYTES", 10)
    z = make_zip(tmp_path / "a.zip", [("a.md", "x" * 6), ("b.md", "x" * 6)])
    dest = tmp_path / "out"
    dest.mkdir()
    with pytest.raises(IngestionSourceError, match="too large"):
        repo_sources.extract_zip(z, dest)
    assert list(dest.iterdir()) == []


def test_extract_zip_not_a_zip(tmp_path):
    bad = tmp_path / "a.zip"
    bad.write_bytes(b"not a zip")
    with pytest.raises(IngestionSourceError, match="valid zip"):
        repo_sources.extract_zip(bad, tmp_path)


# ---------------------------------------------------------------------------
# read_pdf_pages
# ---------------------------------------------------------------------------


def blank_pdf(path, pages):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=72, height=72)
    with path.open("wb") as f:
        writer.write(f)
    return path


def test_read_pdf_pages_one_entry_per_page(tmp_path):
    pdf = blank_pdf(tmp_path / "a.pdf", 3)
    assert repo_sources.read_pdf_pages(pdf) == ["", "", ""]


def test_read_pdf_pages_too_long(tmp_path, monkeypatch):
    monkeypatch.setattr(repo_sources, "MAX_PDF_PAGES", 2)
    pdf = blank_pdf(tmp_path / "a.pdf", 3)
    with pytest.raises(IngestionSourceError, match="pages"):
        repo_sources.read_pdf_pages(pdf)


def test_read_pdf_pages_bad_file(tmp_path):
    bad = tmp_path / "a.pdf"
    bad.write_bytes(b"nope")
    with pytest.raises(IngestionSourceError, match="cannot read"):
        repo_sources.read_pdf_pages(bad)


def test_extract_zip_file_then_folder_gives_a_clean_error(tmp_path):
    z = make_zip(tmp_path / "a.zip", [("a.md", "x"), ("a.md/b.md", "y")])
    dest = tmp_path / "out"
    dest.mkdir()
    with pytest.raises(IngestionSourceError, match="conflicting") as info:
        repo_sources.extract_zip(z, dest)
    assert str(tmp_path) not in str(info.value)


def test_walk_repo_skips_macos_junk(tmp_path):
    (tmp_path / "__MACOSX").mkdir()
    (tmp_path / "__MACOSX" / "a.md").write_text("junk")
    (tmp_path / "._b.md").write_bytes(b"\x00\x05\x16junk")
    (tmp_path / "real.md").write_text("# T\n\nbody\n")
    files, _ = repo_sources.walk_repo(tmp_path)
    assert [f.path for f in files] == ["real.md"]
