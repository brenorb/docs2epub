import base64

from docs2epub.kindle_images import KindleImageProcessor


PNG_1X1 = base64.b64decode(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO7+X8sAAAAASUVORK5CYII="
)


class DummyResponse:
  def __init__(self, *, content: bytes, content_type: str) -> None:
    self.content = content
    self.headers = {"content-type": content_type}

  def raise_for_status(self) -> None:
    return None


class DummySession:
  def __init__(self, responses: dict[str, DummyResponse]) -> None:
    self.headers = {}
    self._responses = responses
    self.calls: list[str] = []

  def get(self, url: str, timeout: int = 30) -> DummyResponse:
    self.calls.append(url)
    response = self._responses.get(url)
    if response is None:
      raise AssertionError(f"unexpected url fetch: {url}")
    return response


def test_kindle_image_processor_downloads_and_rewrites_relative_png(tmp_path):
  session = DummySession(
    responses={
      "https://example.com/docs/images/cover.png": DummyResponse(
        content=PNG_1X1,
        content_type="image/png",
      ),
    }
  )
  processor = KindleImageProcessor(assets_dir=tmp_path / "assets", session=session)

  src = processor.rewrite("images/cover.png", base_url="https://example.com/docs/intro")

  assert src is not None
  assert src.startswith("assets/")
  assert (tmp_path / src).exists()


def test_kindle_image_processor_converts_svg_to_png(monkeypatch, tmp_path):
  session = DummySession(
    responses={
      "https://example.com/images/diagram.svg": DummyResponse(
        content=b"<svg></svg>",
        content_type="image/svg+xml",
      ),
    }
  )
  processor = KindleImageProcessor(assets_dir=tmp_path / "assets", session=session)

  monkeypatch.setattr(
    "docs2epub.kindle_images._svg_to_png_bytes",
    lambda raw: PNG_1X1,
  )

  src = processor.rewrite("/images/diagram.svg", base_url="https://example.com/docs/intro")

  assert src is not None
  assert src.endswith(".png")
  assert (tmp_path / src).exists()


def test_kindle_image_processor_caches_downloaded_assets(tmp_path):
  session = DummySession(
    responses={
      "https://example.com/docs/images/cover.png": DummyResponse(
        content=PNG_1X1,
        content_type="image/png",
      ),
    }
  )
  processor = KindleImageProcessor(assets_dir=tmp_path / "assets", session=session)

  a = processor.rewrite("images/cover.png", base_url="https://example.com/docs/intro")
  b = processor.rewrite("images/cover.png", base_url="https://example.com/docs/intro")

  assert a == b
  assert session.calls == ["https://example.com/docs/images/cover.png"]


def test_jpeg_stays_compressed():
  import io
  from PIL import Image
  from docs2epub.kindle_images import _to_kindle_image
  buffer = io.BytesIO()
  Image.new("RGB", (20, 20), "blue").save(buffer, format="JPEG")
  raw = buffer.getvalue()
  converted, suffix = _to_kindle_image(raw, media_type="image/jpeg", ext_hint=".jpg")
  assert suffix == ".jpg"
  assert converted == raw


def test_failed_image_download_is_cached(tmp_path):
  import requests
  class FailedSession:
    calls = 0
    def get(self, url, timeout):
      self.calls += 1
      raise requests.Timeout("unavailable")
  session = FailedSession()
  processor = KindleImageProcessor(assets_dir=tmp_path / "assets", session=session)
  assert processor.rewrite("/missing.png", "https://example.com") is None
  assert processor.rewrite("/missing.png", "https://example.com") is None
  assert session.calls == 1


def test_prefetch_overlaps_unique_downloads_and_caches_failures(monkeypatch, tmp_path):
  from threading import Barrier, Lock
  import requests
  barrier = Barrier(4, timeout=3)
  calls = []
  lock = Lock()
  class Session:
    def __init__(self):
      self.headers = {}
    def get(self, url, timeout):
      with lock:
        calls.append(url)
      barrier.wait()
      if url.endswith("missing"):
        raise requests.Timeout("missing")
      return DummyResponse(content=PNG_1X1, content_type="image/png")
    def close(self):
      pass
  monkeypatch.setattr("docs2epub.kindle_images.requests.Session", Session)
  processor = KindleImageProcessor(assets_dir=tmp_path / "assets")
  sources = [(f"/{name}", "https://example.com/book") for name in ("one", "two", "three", "missing", "one")]
  processor.prefetch(sources)
  assert len(calls) == 4
  for source, base in sources[:3]:
    target = processor.rewrite(source, base)
    assert target is not None and (tmp_path / target).is_file()
  assert processor.rewrite("/missing", "https://example.com/book") is None
  assert len(calls) == 4


def test_prefetch_preserves_explicit_session_and_ignores_non_http_sources(tmp_path):
  session = DummySession({"https://example.com/one.png": DummyResponse(content=PNG_1X1, content_type="image/png")})
  processor = KindleImageProcessor(assets_dir=tmp_path / "assets", session=session)
  processor.prefetch([("/one.png", "https://example.com/book"), ("data:image/png;base64,abc", ""),
                      ("file:///secret", ""), ("", "")])
  assert session.calls == ["https://example.com/one.png"]
  assert processor.rewrite("/one.png", "https://example.com/book") is not None
