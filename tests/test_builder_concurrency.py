from threading import Barrier, Lock
from types import SimpleNamespace

import pytest
import requests

from docs2epub.epub import EpubMetadata, build_epub
from docs2epub.model import Chapter
from docs2epub.pandoc_epub2 import PandocEpub2Options, build_epub2_with_pandoc
from test_kindle_images import PNG_1X1


@pytest.mark.parametrize("format", ["epub2", "epub3"])
@pytest.mark.parametrize("keep_images", [True, False])
def test_builders_download_unique_images_concurrently(monkeypatch, tmp_path, format, keep_images):
  barrier = Barrier(4, timeout=3)
  calls = []
  lock = Lock()
  class Session:
    def __init__(self):
      self.headers = {}
    def get(self, url, *, timeout):
      with lock:
        calls.append(url)
      barrier.wait()
      response = requests.Response()
      response.status_code = 200
      response.headers["content-type"] = "image/png"
      response._content = PNG_1X1
      return response
    def close(self):
      pass
  monkeypatch.setattr("docs2epub.http.requests.Session", Session)
  monkeypatch.setattr("docs2epub.pandoc_epub2.ensure_pandoc", lambda: "pandoc")
  monkeypatch.setattr("docs2epub.pandoc_epub2.subprocess.run", lambda *a, **k: SimpleNamespace(returncode=0, stderr=""))
  html = "".join(f'<img src="/{i}.png">' for i in range(4))
  chapters = [Chapter(1, "One", "https://example.com/one", html), Chapter(2, "Two", "https://example.com/two", html)]
  if format == "epub3":
    build_epub(chapters=chapters, out_file=tmp_path / "book.epub",
               meta=EpubMetadata("Book", "Author"), keep_images=keep_images)
  else:
    build_epub2_with_pandoc(chapters=chapters, out_file=tmp_path / "book.epub",
      title="Book", author="Author", language="en", publisher=None, identifier=None,
      verbose=False, options=PandocEpub2Options(keep_images=keep_images))
  assert len(calls) == (4 if keep_images else 0)
