"""Athena's library: index your own documents so she can search them.

Reads library-folders.txt (next to this script): one folder per line, plus
"skip: <name>" lines for subfolders to leave out (app data like FL Studio).
Only document-type files are read (notes, Word, PDF, code, ...), never photos,
videos, logs or files that look like secrets. Everything stays on this PC.

Run through the launcher:  athena library
"""

from __future__ import annotations

import os
import sqlite3
import sys
import time
from pathlib import Path

from openjarvis.cli.memory_cmd import _get_backend
from openjarvis.security.file_policy import is_sensitive_file
from openjarvis.tools.storage.chunking import ChunkConfig
from openjarvis.tools.storage.ingest import ingest_path

LIST_FILE = Path(__file__).resolve().parent / "library-folders.txt"
DB_FILE = Path(__file__).resolve().parent / "memory.db"

DOC_TYPES = {
    ".txt", ".md", ".markdown", ".rst", ".pdf", ".docx", ".csv",
    ".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".java", ".c", ".cpp",
    ".h", ".cs", ".go", ".rs", ".rb", ".php", ".sh", ".ps1", ".sql", ".ipynb",
}
MAX_BYTES = 10 * 1024 * 1024  # skip anything over 10 MB
ALWAYS_SKIP = {"__pycache__", "node_modules", ".git", ".venv", "venv", "site-packages"}


def read_list() -> tuple[list[Path], set[str]]:
    roots, skips = [], set()
    for line in LIST_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("skip:"):
            skips.add(line[5:].strip().lower())
        else:
            roots.append(Path(os.path.expandvars(line)).expanduser())
    return roots, skips


def find_documents(root: Path, skips: set[str]):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames
                       if not d.startswith(".") and d.lower() not in skips and d not in ALWAYS_SKIP]
        for name in filenames:
            p = Path(dirpath) / name
            if p.suffix.lower() not in DOC_TYPES or name.startswith("."):
                continue
            try:
                if p.stat().st_size > MAX_BYTES or is_sensitive_file(p):
                    continue
            except OSError:
                continue
            yield p


def indexed_sources() -> set[str]:
    if not DB_FILE.exists():
        return set()
    with sqlite3.connect(DB_FILE) as c:
        try:
            return {r[0] for r in c.execute("select distinct source from documents")}
        except sqlite3.Error:
            return set()


def main() -> None:
    if not LIST_FILE.exists():
        sys.exit(f"No {LIST_FILE.name} found next to this script.")
    roots, skips = read_list()
    # Small passages (~160 words): a search hands her only the posts or paragraphs that match,
    # not 500-word blocks. With 512, one saved-posts question took 8 minutes on the NUC's brain.
    cfg = ChunkConfig(chunk_size=160, chunk_overlap=20)
    t0 = time.time()
    by_source: dict[str, list] = {}
    for root in roots:
        if not root.exists():
            print(f"  (missing, skipped) {root}")
            continue
        n = 0
        for doc in find_documents(root, skips):
            try:
                for c in ingest_path(doc, config=cfg):
                    by_source.setdefault(c.source, []).append(
                        (c.content, {"offset": c.offset, "index": c.index}))
                n += 1
            except Exception as e:  # unreadable file - keep going
                print(f"  (couldn't read) {doc.name}: {str(e).splitlines()[0][:120]}")
        print(f"  {root}: {n} documents")

    stale = indexed_sources() - set(by_source)  # deleted files, or ones no longer included
    mem = _get_backend(None)
    try:
        for source in stale:
            mem.replace_source(source, [])
        for source, docs in by_source.items():
            mem.replace_source(source, docs)  # re-running updates files instead of duplicating
    finally:
        if hasattr(mem, "close"):
            mem.close()
    passages = sum(len(d) for d in by_source.values())
    print(f"Library updated: {len(by_source)} documents ({passages} passages), "
          f"{len(stale)} old entries removed, in {time.time() - t0:.0f}s.")


if __name__ == "__main__":
    main()
