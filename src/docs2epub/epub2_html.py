"""Prepare a set of HTML documents for Pandoc's EPUB2 chapter splitting."""
from __future__ import annotations

from html import escape
from urllib.parse import quote, unquote, urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from .book_links import canonicalize_book_url
from .model import Chapter


def _key(url: str) -> str:
  canonical = canonicalize_book_url(url)
  for suffix in ("/index.html", "/index.htm"):
    if canonical.endswith(suffix):
      return canonical.removesuffix(suffix)
  return canonical


def prepare_documents(chapters: list[Chapter], fragments: list[str]) -> list[BeautifulSoup]:
  documents = []
  destinations = {}
  for number, (chapter, fragment) in enumerate(zip(chapters, fragments, strict=True), 1):
    doc = BeautifulSoup(fragment, "lxml")
    if doc.body is None:
      doc = BeautifulSoup("<html><body></body></html>", "lxml")
    doc.body.attrs.clear()
    title = doc.body.find("h1")
    if title is None:
      title = doc.new_tag("h1")
      doc.body.insert(0, title)
    title.clear()
    title.string = chapter.title.removesuffix(" ¶")
    chapter_id = f"docs2epub-ch{number}"
    title_id = title.get("id")
    title["id"] = chapter_id
    anchors = {title_id: chapter_id} if title_id else {}
    # Namespace original IDs: Pandoc resolves a cross-chapter #target and
    # writes the correct file name after splitting. Source HTML names are
    # not present in the final EPUB.
    for position, t in enumerate(doc.body.find_all(attrs={"id": True}), 1):
      if t is title:
        continue
      original_id = str(t["id"])
      new_id = f"{chapter_id}-a{position}"
      anchors.setdefault(original_id, new_id)
      t["id"] = new_id
      is_footnote = t.name == "li" and (
        t.find_parent(attrs={"role": "doc-endnotes"}) is not None
        or t.find_parent(class_="footnotes") is not None
      )
      if t.name not in {"h1", "h2", "h3", "h4", "h5", "h6", "span", "a"} and not is_footnote:
        # Pandoc discards attributes on definition terms and several other
        # HTML nodes. Explicit spans keep these API and figure anchors alive.
        marker = doc.new_tag("span", id=new_id)
        t.attrs.pop("id")
        if t.name in {"dt", "td", "th", "li"}:
          t.insert(0, marker)
        else:
          t.insert_before(marker)
    destinations[_key(chapter.url)] = (chapter_id, anchors)
    for tag in doc.select("a.headerlink"):
      # Sphinx's paragraph sign is a web-only heading permalink.
      if tag.get_text(strip=True) in {"¶", "", "#", "🔗"}:
        tag.decompose()
    for pre in doc.find_all("pre"):
      # Pygments wraps code tokens in spans. Flatten them into a proper
      # code block so Pandoc doesn't turn indentation into inline HTML.
      code = doc.new_tag("code")
      code.string = pre.get_text()
      pre.clear()
      pre.append(code)
    documents.append(doc)

  for chapter, doc in zip(chapters, documents, strict=True):
    for link in doc.find_all("a", href=True):
      link.attrs.pop("target", None)
      href = str(link["href"]).strip()
      if not href:
        continue
      try:
        absolute = urljoin(chapter.url, href)
        parsed = urlsplit(absolute)
      except ValueError:
        continue
      if parsed.scheme not in {"https", "http"}:
        continue
      known = destinations.get(_key(absolute))
      if known:
        chapter_id, anchors = known
        target = anchors.get(unquote(parsed.fragment)) if parsed.fragment else chapter_id
        if target:
          link["href"] = f"#{quote(target)}"
          continue
      # Assets such as an official PDF remain clickable on the web.
      link["href"] = absolute
  return documents


def wrap_document(doc: BeautifulSoup, *, title: str, language: str) -> str:
  return (
    f'<!doctype html>\n<html lang="{escape(language, quote=True)}"><head>'
    f'<meta charset="utf-8"><title>{escape(title)}</title></head>'
    f'<body>{doc.body.decode_contents()}</body></html>\n'
  )
