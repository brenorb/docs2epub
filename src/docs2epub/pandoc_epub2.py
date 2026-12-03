from __future__ import annotations

import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from bs4 import BeautifulSoup

from .epub2_html import prepare_documents, wrap_document
from .epub2_math import embed_formulas
from .book_links import repair_book_fragments
from .kindle_html import clean_html_for_kindle_epub2
from .kindle_images import KindleImageProcessor
from .model import Chapter
from .pandoc import ensure_pandoc


@dataclass(frozen=True)
class PandocEpub2Options:
  toc: bool = True
  toc_depth: int = 2
  split_level: int = 1
  keep_images: bool = True


def _summarize_pandoc_warnings(stderr: str) -> str:
  warnings = [line for line in stderr.splitlines() if line.startswith("[WARNING]")]
  if not warnings:
    return ""

  resource = [w for w in warnings if "Could not fetch resource" in w]
  duplicate = [w for w in warnings if "Duplicate identifier" in w]

  parts: list[str] = []
  parts.append(f"pandoc warnings: {len(warnings)} (use -v to see full output)")
  if duplicate:
    parts.append(f"- Duplicate identifier: {len(duplicate)} (usually safe; affects internal anchors)")
  if resource:
    parts.append(
      f"- Missing resources: {len(resource)} (some images may be dropped; use --keep-images/-v to inspect)"
    )

  return "\n".join(parts)


def build_epub2_with_pandoc(
  *,
  chapters: Iterable[Chapter],
  out_file: str | Path,
  title: str,
  author: str,
  language: str,
  publisher: str | None,
  identifier: str | None,
  verbose: bool,
  options: PandocEpub2Options | None = None,
) -> Path:
  pandoc = ensure_pandoc()

  opts = options or PandocEpub2Options()
  chapter_list = repair_book_fragments(list(chapters))
  out_path = Path(out_file).expanduser().resolve()
  out_path.parent.mkdir(parents=True, exist_ok=True)

  with tempfile.TemporaryDirectory(prefix="docs2epub-pandoc-") as tmp:
    tmp_path = Path(tmp)
    image_processor = KindleImageProcessor(assets_dir=tmp_path / "assets") if opts.keep_images else None
    sources = [BeautifulSoup(ch.html, "lxml") for ch in chapter_list]
    if image_processor is not None:
      image_processor.prefetch((str(image.get("src") or ""), ch.url)
                               for ch, soup in zip(chapter_list, sources, strict=True)
                               for image in soup.find_all("img"))

    fragments = [
      clean_html_for_kindle_epub2(
        soup, keep_images=opts.keep_images, base_url=ch.url,
        image_rewriter=image_processor.rewrite if image_processor is not None else None,
      )
      for ch, soup in zip(chapter_list, sources, strict=True)
    ]
    del sources
    documents = prepare_documents(chapter_list, fragments)
    embed_formulas(pandoc, documents, tmp_path / "assets")
    html_files: list[str] = []
    for ch, document in zip(chapter_list, documents, strict=True):
      fp = tmp_path / f"chapter_{ch.index:04d}.html"
      fp.write_text(wrap_document(document, title=ch.title, language=language), encoding="utf-8")
      html_files.append(fp.name)

    cmd: list[str] = [
      pandoc,
      "--to",
      "epub2",
      "--metadata",
      f"title={title}",
      "--metadata",
      f"author={author}",
      "--metadata",
      f"language={language}",
      "--metadata",
      "encoding=UTF-8",
      "--standalone",
      "--split-level",
      str(opts.split_level),
    ]

    if publisher:
      cmd.extend(["--metadata", f"publisher={publisher}"])

    if identifier:
      # Keep identifier stable for Kindle.
      cmd.extend(["--metadata", f"identifier={identifier}"])

    if opts.toc:
      cmd.extend(["--toc", "--toc-depth", str(opts.toc_depth)])

    cmd.extend(["--resource-path", str(tmp_path)])
    cmd.extend(["-o", str(out_path)])
    cmd.extend(html_files)

    proc = subprocess.run(
      cmd,
      stdout=subprocess.PIPE,
      stderr=subprocess.PIPE,
      text=True,
      cwd=tmp_path,
    )

    if proc.returncode != 0:
      # On failure, always show stderr.
      raise RuntimeError(f"pandoc failed (exit {proc.returncode}):\n{proc.stderr.strip()}")

    if verbose and proc.stderr.strip():
      print(proc.stderr.strip(), file=sys.stderr)
    elif proc.stderr.strip():
      summary = _summarize_pandoc_warnings(proc.stderr)
      if summary:
        print(summary, file=sys.stderr)

  return out_path
