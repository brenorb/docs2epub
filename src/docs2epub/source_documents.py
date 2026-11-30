"""Convert source documents with native semantics into book HTML."""
from __future__ import annotations

import subprocess
import re
import sys
import tempfile
from collections.abc import Callable
from urllib.parse import urljoin, urlparse, unquote
import posixpath

from .pandoc import ensure_pandoc


def expand_asciidoc_includes(source: str, source_url: str, fetch: Callable[[str], str]) -> str:
  root_url = source_url.rsplit("/", 1)[0] + "/"
  root = urlparse(root_url)

  def expand(text: str, url: str, chain: tuple[str, ...]) -> str:
    def replace(match: re.Match) -> str:
      target = urljoin(url, match.group(1))
      parsed = urlparse(target)
      path = posixpath.normpath(unquote(parsed.path))
      if parsed.scheme not in {"http", "https"} or parsed.netloc != root.netloc or not path.startswith(root.path):
        raise RuntimeError(f"AsciiDoc include outside source directory: {target}")
      if target in chain or len(chain) >= 16:
        raise RuntimeError(f"Cyclic or overly deep AsciiDoc include: {target}")
      if match.group(2).strip():
        raise RuntimeError(f"Unsupported AsciiDoc include options: {match.group(2)}")
      return expand(fetch(target), target, (*chain, target))
    return re.sub(r"^include::([^\[\r\n]+)\[([^\]\r\n]*)\]\s*$", replace, text, flags=re.M)

  return expand(source, source_url, (source_url,))


def render_asciidoc(source: str) -> str:
  if re.search(r"\binclude\d?::", source):
    raise RuntimeError("AsciiDoc includes must be expanded from the source URL before conversion")
  # Safe mode disables source-controlled commands. DocBook
  # avoids the executable conditionals in AsciiDoc's own HTML configuration.
  with tempfile.TemporaryDirectory(prefix="docs2epub-asciidoc-") as directory:
    document = subprocess.run(
      [sys.executable, "-m", "asciidoc", "--safe", "-s", "-b", "docbook", "-o", "-", "-"],
      input=source, capture_output=True, text=True, encoding="utf-8",
      cwd=directory, timeout=120,
    )
    if document.returncode:
      raise RuntimeError(f"AsciiDoc conversion failed: {document.stderr.strip()}")
    html = subprocess.run(
      [ensure_pandoc(), "-f", "docbook", "-t", "html5"],
      input=document.stdout, capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    if html.returncode:
      raise RuntimeError(f"Pandoc could not read AsciiDoc output: {html.stderr.strip()}")
    return html.stdout
