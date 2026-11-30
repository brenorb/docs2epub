from __future__ import annotations

from urllib.parse import urljoin, urlparse, unquote
from dataclasses import replace
import re

from bs4 import BeautifulSoup, Tag
from .model import Chapter


def repair_book_fragments(chapters: list[Chapter]) -> list[Chapter]:
  """Resolve static equivalents of generated headings and legacy figure links."""
  documents = [BeautifulSoup(ch.html, "lxml") for ch in chapters]
  targets: dict[str, dict[str, str]] = {}
  aliases: dict[str, dict[str, set[str]]] = {}
  global_ids: dict[str, set[str]] = {}

  def normalized(value: str) -> str:
    return re.sub(r"[\W_]+", "", unquote(value)).casefold()

  for chapter, doc in zip(chapters, documents, strict=True):
    key = canonicalize_book_url(chapter.url)
    ids = {str(tag["id"]) for tag in doc.find_all(id=True)}
    for heading in doc.find_all(re.compile(r"^h[1-6]$")):
      if not heading.get("id"):
        candidate = re.sub(r"[^\w]+", "-", heading.get_text(" ", strip=True).lower()).strip("-")
        if candidate and candidate not in ids:
          heading["id"] = candidate
          ids.add(candidate)
    targets[key] = {value: value for value in ids}
    aliases[key] = {}
    for value in ids:
      global_ids.setdefault(value, set()).add(chapter.url)
      variants = [value, re.sub(r"^(fig|tbl|eq|sec)-", "", value)]
      for variant in variants:
        aliases[key].setdefault(normalized(variant), set()).add(value)

  for chapter, doc in zip(chapters, documents, strict=True):
    for link in doc.select("a[href]"):
      href = str(link["href"])
      parsed = urlparse(urljoin(chapter.url, href))
      fragment = unquote(parsed.fragment)
      key = canonicalize_book_url(parsed.geturl())
      if not fragment or key not in targets or fragment in targets[key]:
        continue
      candidates = aliases[key].get(normalized(fragment), set())
      if len(candidates) == 1:
        repaired = next(iter(candidates))
        link["href"] = href.split("#", 1)[0] + "#" + repaired
      elif href.startswith("#") and len(global_ids.get(fragment, set())) == 1:
        link["href"] = next(iter(global_ids[fragment])) + "#" + fragment
  return [replace(ch, html=doc.body.decode_contents() if doc.body else str(doc))
          for ch, doc in zip(chapters, documents, strict=True)]


def canonicalize_book_url(url: str) -> str:
  parsed = urlparse(url)
  path = parsed.path or "/"
  if path != "/" and path.endswith("/"):
    path = path.rstrip("/")
  return parsed._replace(
    scheme=parsed.scheme.lower(),
    netloc=parsed.netloc.lower(),
    path=path,
    query="",
    fragment="",
  ).geturl()


def rewrite_internal_book_links(
  html_fragment: str,
  *,
  current_url: str,
  chapter_file_by_url: dict[str, str],
  chapter_anchors_by_url: dict[str, set[str]] | None = None,
) -> str:
  soup = BeautifulSoup(html_fragment, "lxml")
  current_key = canonicalize_book_url(current_url)
  current_book_href = chapter_file_by_url.get(current_key)

  for anchor in soup.find_all("a", href=True):
    raw_href = str(anchor.get("href") or "").strip()
    if not raw_href or raw_href.startswith(("mailto:", "tel:", "javascript:")):
      continue
    if raw_href.startswith("#") and chapter_anchors_by_url is None and not (current_book_href or "").startswith("#"):
      continue

    abs_url = urljoin(current_url, raw_href)
    parsed = urlparse(abs_url)
    if parsed.scheme not in {"http", "https"}:
      continue

    target_key = canonicalize_book_url(abs_url)
    target_book_href = chapter_file_by_url.get(target_key)
    if not target_book_href:
      continue
    if (parsed.fragment and chapter_anchors_by_url is not None
        and unquote(parsed.fragment) not in chapter_anchors_by_url.get(target_key, set())):
      anchor["href"] = abs_url
      continue

    # Pandoc combines its inputs, then splits the EPUB into new filenames.
    # Global chapter anchors survive that split; input-file links do not.
    if target_book_href.startswith("#"):
      anchor["href"] = target_book_href + (f"-{parsed.fragment}" if parsed.fragment else "")
      continue

    if target_book_href == current_book_href and parsed.fragment:
      anchor["href"] = f"#{parsed.fragment}"
      continue

    if parsed.fragment:
      anchor["href"] = f"{target_book_href}#{parsed.fragment}"
      continue

    anchor["href"] = target_book_href

  if soup.body is not None:
    return soup.body.decode_contents().strip()
  return str(soup).strip()


def remove_heading_keep_anchor(heading: Tag) -> None:
  """Remove duplicate title text without invalidating incoming fragment links."""
  anchor_id = heading.get("id")
  if anchor_id:
    heading.name = "span"
    heading.clear()
    heading.attrs = {"id": anchor_id}
  else:
    heading.decompose()


def namespace_html_ids(html_fragment: str, prefix: str) -> str:
  """Give combined Pandoc inputs disjoint anchor namespaces."""
  soup = BeautifulSoup(html_fragment, "lxml")
  for el in soup.find_all(attrs={"id": True}):
    el["id"] = f"{prefix}-{el['id']}"
  return soup.body.decode_contents() if soup.body is not None else str(soup)
