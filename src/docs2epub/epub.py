from __future__ import annotations

import uuid
import tempfile
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from bs4 import BeautifulSoup
from ebooklib import epub

from .book_links import canonicalize_book_url, remove_heading_keep_anchor, rewrite_internal_book_links, repair_book_fragments
from .model import Chapter
from .kindle_images import KindleImageProcessor
from .html_blocks import promote_paragraph_blocks


EPUB_CSS = """
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  line-height: 1.55;
}
pre, code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
}
pre {
  white-space: pre-wrap;
  word-wrap: break-word;
  padding: 0.75rem;
  border: 1px solid #ddd;
  border-radius: 0.5rem;
  background: #f7f7f7;
}
.chapter-sep {
  margin-top: 1.75rem;
  border-top: 1px solid #ddd;
}
"""


@dataclass(frozen=True)
class EpubMetadata:
  title: str
  author: str
  language: str = "en"
  identifier: str | None = None
  publisher: str | None = None
  created_at: datetime | None = None


def _extract_body_inner_html(html: str) -> str:
  soup = BeautifulSoup(html, "lxml")
  promote_paragraph_blocks(soup)
  body = soup.find("body")
  if not body:
    return str(soup)
  return body.decode_contents()


def _strip_first_h1(html_fragment: str) -> str:
  soup = BeautifulSoup(html_fragment, "lxml")
  first_h1 = soup.find("h1")
  if first_h1:
    remove_heading_keep_anchor(first_h1)
  body = soup.find("body")
  if body:
    return body.decode_contents()
  return str(soup)


def _prepare_images(chapters: list[Chapter], *, keep_images: bool):
  prepared = []
  images: dict[str, epub.EpubItem] = {}
  with tempfile.TemporaryDirectory(prefix="docs2epub-images-") as temporary:
    processor = KindleImageProcessor(assets_dir=Path(temporary) / "assets") if keep_images else None
    documents = [BeautifulSoup(chapter.html, "lxml") for chapter in chapters]
    if processor is not None:
      processor.prefetch((str(image.get("src") or ""), chapter.url)
                         for chapter, soup in zip(chapters, documents, strict=True)
                         for image in soup.find_all("img"))
    for chapter, soup in zip(chapters, documents, strict=True):
      chapter_images = soup.find_all("img")
      if not chapter_images:
        prepared.append(chapter)
        continue
      for image in chapter_images:
        source = str(image.get("src") or "")
        target = processor.rewrite(source, chapter.url) if processor and source else None
        if target is None:
          image.decompose()
          continue
        if target not in images:
          suffix = Path(target).suffix
          images[target] = epub.EpubItem(
            uid=Path(target).stem,
            file_name=target,
            media_type={".gif": "image/gif", ".jpg": "image/jpeg"}.get(suffix, "image/png"),
            content=(Path(temporary) / target).read_bytes(),
          )
        image["src"] = target
        for attr in ("srcset", "sizes", "loading", "onload", "onerror"):
          image.attrs.pop(attr, None)
      prepared.append(replace(chapter, html=str(soup)))
  return prepared, list(images.values())


def build_epub(
  *,
  chapters: Iterable[Chapter],
  out_file: str | Path,
  meta: EpubMetadata,
  keep_images: bool = True,
) -> Path:
  out_path = Path(out_file)
  out_path.parent.mkdir(parents=True, exist_ok=True)
  chapter_list, images = _prepare_images(repair_book_fragments(list(chapters)), keep_images=keep_images)
  chapter_file_by_url = {canonicalize_book_url(ch.url): f"chap_{ch.index:03d}.xhtml" for ch in chapter_list}
  chapter_anchors_by_url = {
    canonicalize_book_url(ch.url): {str(tag["id"]) for tag in BeautifulSoup(ch.html, "lxml").find_all(id=True)}
    for ch in chapter_list
  }

  book = epub.EpubBook()
  for image in images:
    book.add_item(image)

  identifier = meta.identifier or f"urn:uuid:{uuid.uuid4()}"
  book.set_identifier(identifier)
  book.set_title(meta.title)
  book.set_language(meta.language)
  book.add_author(meta.author)

  if meta.publisher:
    book.add_metadata("DC", "publisher", meta.publisher)

  created_at = meta.created_at or datetime.now(timezone.utc)
  book.add_metadata("DC", "date", created_at.isoformat())

  style_item = epub.EpubItem(
    uid="style_nav",
    file_name="style/style.css",
    media_type="text/css",
    content=EPUB_CSS.encode("utf-8"),
  )
  book.add_item(style_item)

  chapter_items: list[epub.EpubHtml] = []
  toc_items: list[epub.Link] = []

  for ch in chapter_list:
    html_with_rewritten_links = rewrite_internal_book_links(
      ch.html,
      current_url=ch.url,
      chapter_file_by_url=chapter_file_by_url,
      chapter_anchors_by_url=chapter_anchors_by_url,
    )
    body_inner = _extract_body_inner_html(html_with_rewritten_links)
    body_inner = _strip_first_h1(body_inner)

    content = f"""<h1>{ch.title}</h1>
<div class=\"chapter-sep\"></div>
{body_inner}
"""

    item = epub.EpubHtml(
      title=ch.title,
      file_name=f"chap_{ch.index:03d}.xhtml",
      lang=meta.language,
    )
    item.content = content
    item.add_item(style_item)

    book.add_item(item)
    chapter_items.append(item)
    toc_items.append(epub.Link(item.file_name, ch.title, f"chap_{ch.index:03d}"))

  book.toc = tuple(toc_items)
  book.spine = ["nav", *chapter_items]

  book.add_item(epub.EpubNcx())
  book.add_item(epub.EpubNav())

  epub.write_epub(str(out_path), book, {})
  return out_path
