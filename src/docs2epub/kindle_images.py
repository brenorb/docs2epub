from __future__ import annotations

import hashlib
import io
from pathlib import Path
from collections.abc import Iterable
from contextlib import closing
from urllib.parse import urljoin, urlparse

import requests
from PIL import Image, UnidentifiedImageError
from .http import fetch_responses


def _asset_url(src: str, base_url: str) -> str | None:
  if not src.strip():
    return None
  url = urljoin(base_url, src.strip())
  return url if urlparse(url).scheme in {"http", "https"} else None


def _svg_to_png_bytes(raw_svg: bytes) -> bytes:
  import cairosvg

  return cairosvg.svg2png(bytestring=raw_svg)


def _to_kindle_image(raw: bytes, *, media_type: str, ext_hint: str) -> tuple[bytes, str]:
  media_type = media_type.lower()
  ext_hint = ext_hint.lower()

  if media_type == "image/svg+xml" or ext_hint == ".svg":
    return _svg_to_png_bytes(raw), ".png"

  if media_type == "image/gif" or ext_hint == ".gif":
    return raw, ".gif"

  try:
    with Image.open(io.BytesIO(raw)) as image:
      image.load()
      if image.format == "JPEG":
        return raw, ".jpg"
      # Kindle accepts PNG/JPEG/GIF. Normalize everything else to PNG.
      with io.BytesIO() as converted:
        image.save(converted, format="PNG")
        return converted.getvalue(), ".png"
  except (UnidentifiedImageError, OSError) as exc:
    raise ValueError("unsupported image content") from exc


class KindleImageProcessor:
  def __init__(
    self,
    *,
    assets_dir: Path,
    session: requests.Session | None = None,
    timeout_s: int = 30,
  ) -> None:
    self.assets_dir = Path(assets_dir)
    self.assets_dir.mkdir(parents=True, exist_ok=True)
    self._session = session or requests.Session()
    self._owns_session = session is None
    self._timeout_s = timeout_s
    self._cache: dict[str, str | None] = {}

  def rewrite(self, src: str, base_url: str) -> str | None:
    abs_url = _asset_url(src, base_url)
    if abs_url is None:
      return None

    if abs_url in self._cache:
      return self._cache[abs_url]

    rel = self._download_and_convert(abs_url)
    self._cache[abs_url] = rel
    return rel

  def prefetch(self, sources: Iterable[tuple[str, str]], *, max_workers: int = 4) -> None:
    """Download unique assets concurrently, then convert on the calling thread."""
    if max_workers < 1:
      raise ValueError("max_workers must be positive")
    if not self._owns_session or max_workers == 1:
      # Custom sessions may carry state that cannot be safely cloned or shared.
      for src, base_url in sources:
        self.rewrite(src, base_url)
      return
    urls = dict.fromkeys(url for src, base in sources if (url := _asset_url(src, base)) is not None)
    pending = (url for url in urls if url not in self._cache)
    with closing(fetch_responses(
      pending, headers=self._session.headers, timeout=self._timeout_s, max_workers=max_workers,
    )) as responses:
      for url, response in responses:
        self._cache[url] = None if isinstance(response, requests.RequestException) else self._store_response(url, response)

  def _download_and_convert(self, abs_url: str) -> str | None:
    try:
      response = self._session.get(abs_url, timeout=self._timeout_s)
    except requests.RequestException:
      return None
    return self._store_response(abs_url, response)

  def _store_response(self, abs_url: str, response: requests.Response) -> str | None:
    try:
      response.raise_for_status()
    except requests.RequestException:
      return None

    media_type = str(response.headers.get("content-type") or "").split(";", 1)[0].strip()
    ext_hint = Path(urlparse(abs_url).path).suffix

    try:
      converted, suffix = _to_kindle_image(response.content, media_type=media_type, ext_hint=ext_hint)
    except Exception:
      return None

    digest = hashlib.sha256(abs_url.encode("utf-8")).hexdigest()[:16]
    name = f"img-{digest}{suffix}"
    out_file = self.assets_dir / name
    if not out_file.exists():
      out_file.write_bytes(converted)
    return f"{self.assets_dir.name}/{name}"
