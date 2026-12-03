import pytest
import requests

from docs2epub.docusaurus_next import DocusaurusNextOptions, iter_docusaurus_next


def test_iter_docusaurus_next_falls_back_to_main_when_no_article(monkeypatch):
  html = """
  <!doctype html>
  <html>
    <body>
      <main>
        <div>
          <h1>Overview</h1>
          <p>Hello world</p>
        </div>
      </main>
    </body>
  </html>
  """

  class DummyResponse:
    text = html

    def raise_for_status(self) -> None:
      return None

  class DummySession:
    def __init__(self) -> None:
      self.headers = {}

    def get(self, url: str, timeout: int = 30) -> DummyResponse:
      return DummyResponse()

  monkeypatch.setattr(
    "docs2epub.docusaurus_next.requests.Session",
    lambda: DummySession(),
  )

  options = DocusaurusNextOptions(start_url="https://example.com/docs", sleep_s=0)
  chapters = iter_docusaurus_next(options)

  assert len(chapters) == 1
  assert chapters[0].title == "Overview"
  assert "Hello world" in chapters[0].html


def test_iter_docusaurus_next_uses_content_area_container(monkeypatch):
  html = """
  <!doctype html>
  <html>
    <body>
      <div id="content-area">
        <header><h1>Specification</h1></header>
        <p>Rendered docs content.</p>
      </div>
    </body>
  </html>
  """

  class DummyResponse:
    text = html

    def raise_for_status(self) -> None:
      return None

  class DummySession:
    def __init__(self) -> None:
      self.headers = {}

    def get(self, url: str, timeout: int = 30) -> DummyResponse:
      return DummyResponse()

  monkeypatch.setattr(
    "docs2epub.docusaurus_next.requests.Session",
    lambda: DummySession(),
  )

  options = DocusaurusNextOptions(start_url="https://example.com/specification", sleep_s=0)
  chapters = iter_docusaurus_next(options)

  assert len(chapters) == 1
  assert chapters[0].title == "Specification"
  assert "Rendered docs content." in chapters[0].html


def test_iter_docusaurus_next_strips_documentation_index_from_rendered_container(monkeypatch):
  html = """
  <!doctype html>
  <html>
    <body>
      <div id="content-area">
        <header><h1>Specification</h1></header>
        <blockquote>
          <p>Documentation Index</p>
          <p>Fetch the complete documentation index at: https://example.com/llms.txt</p>
        </blockquote>
        <p>Rendered docs content.</p>
      </div>
    </body>
  </html>
  """

  class DummyResponse:
    text = html

    def raise_for_status(self) -> None:
      return None

  class DummySession:
    def __init__(self) -> None:
      self.headers = {}

    def get(self, url: str, timeout: int = 30) -> DummyResponse:
      return DummyResponse()

  monkeypatch.setattr(
    "docs2epub.docusaurus_next.requests.Session",
    lambda: DummySession(),
  )

  options = DocusaurusNextOptions(start_url="https://example.com/specification", sleep_s=0)
  chapters = iter_docusaurus_next(options)

  assert len(chapters) == 1
  assert chapters[0].title == "Specification"
  assert "Documentation Index" not in chapters[0].html
  assert "Rendered docs content." in chapters[0].html


def test_next_crawl_stops_fetching_at_chapter_limit(monkeypatch):
  start_url = "https://example.com/docs/intro"
  next_url = "https://example.com/docs/second"
  fetched = []

  def get(_session, url, *, timeout):
    fetched.append(url)
    response = requests.Response()
    response.url = url
    if url == start_url:
      response.status_code = 200
      response._content = (
        b'<article><h1>Intro</h1><p>First chapter</p></article>'
        b'<nav aria-label="Docs pages"><a href="/docs/second">Next</a></nav>'
      )
    else:
      assert url == next_url
      response.status_code = 503
    return response

  monkeypatch.setattr(requests.Session, "get", get)
  options = DocusaurusNextOptions(start_url=start_url, max_pages=1, sleep_s=0)

  chapters = iter_docusaurus_next(options)

  assert [chapter.title for chapter in chapters] == ["Intro"]
  assert fetched == [start_url]


@pytest.mark.parametrize("use_explicit_base", [False, True], ids=["current-page", "explicit-base"])
def test_next_crawl_resolves_relative_links(monkeypatch, use_explicit_base):
  origin = "https://example.com"
  start_url = f"{origin}/docs/intro"
  nested_url = f"{origin}/docs/nested/first"
  base_url = f"{origin}/override/" if use_explicit_base else None
  final_url = f"{origin}/override/second" if use_explicit_base else f"{origin}/docs/nested/second"
  pages = {
    start_url: ("Intro", "/docs/nested/first"),
    nested_url: ("Nested first", "second"),
    final_url: ("Second", None),
  }
  fetched = []

  def get(_session, url, *, timeout):
    fetched.append(url)
    assert url in pages, f"unexpected page requested: {url}"
    title, next_href = pages[url]
    html = f"<article><h1>{title}</h1><p>Chapter text</p></article>"
    if next_href:
      html += f'<nav aria-label="Docs pages"><a href="{next_href}">Next</a></nav>'
    response = requests.Response()
    response.url = url
    response.status_code = 200
    response._content = html.encode()
    return response

  monkeypatch.setattr(requests.Session, "get", get)
  options = DocusaurusNextOptions(start_url=start_url, base_url=base_url, sleep_s=0)

  chapters = iter_docusaurus_next(options)

  assert [chapter.url for chapter in chapters] == [start_url, nested_url, final_url]
  assert fetched == [start_url, nested_url, final_url]


def test_directory_scope_preserves_version_directory():
  from docs2epub.docusaurus_next import _infer_root_path
  assert _infer_root_path("https://example.com/en/stable/") == "/en/stable"


def test_page_title_precedes_toc_heading():
  from bs4 import BeautifulSoup
  from docs2epub.docusaurus_next import _extract_title
  body = BeautifulSoup('<main><aside><h2>On this page</h2></aside><h1>Skills</h1><p>Text</p></main>', "lxml")
  assert _extract_title(body.main, fallback_index=1) == "Skills"


def test_index_without_sidebar_expands_book_links(monkeypatch):
  import requests
  pages = {
    "https://example.com/": '<main><h1>Index</h1><ol><li><a href="/one/">One</a></li><li><a href="/two/">Two</a></li></ol></main>',
    "https://example.com/one": '<article><h1>One</h1><p>First chapter.</p></article>',
    "https://example.com/two": '<article><h1>Two</h1><p>Second chapter.</p></article>',
  }
  def get(self, url, **kwargs):
    r = requests.Response()
    r.status_code = 200
    r._content = pages[url].encode()
    r.url = url
    return r
  monkeypatch.setattr(requests.Session, "get", get)
  chapters = iter_docusaurus_next(DocusaurusNextOptions("https://example.com/", sleep_s=0))
  assert [c.title for c in chapters] == ["Index", "One", "Two"]


def test_html_encoding_honors_meta_charset():
  from docs2epub.docusaurus_next import _response_soup
  import requests
  r = requests.Response()
  r._content = '<meta charset="utf-8"><h1>What’s new?</h1>'.encode()
  r.encoding = "ISO-8859-1"
  assert _response_soup(r).h1.get_text() == "What’s new?"


def test_embedded_book_shell_uses_the_primary_frame(monkeypatch):
  import requests
  pages = {
    "https://example.com/book": '<main>Loading book<iframe src="https://content.example.org/book.html"></iframe></main>',
    "https://content.example.org/book.html": '<article><h1>Embedded Book</h1><p>Actual book content.</p></article>',
  }
  def get(self, url, **kwargs):
    r = requests.Response()
    r.status_code = 200
    r._content = pages[url].encode()
    r.url = url
    return r
  monkeypatch.setattr(requests.Session, "get", get)
  chapters = iter_docusaurus_next(DocusaurusNextOptions("https://example.com/book", sleep_s=0))
  assert chapters[0].title == "Embedded Book"
  assert chapters[0].url == "https://content.example.org/book.html"


def test_static_navigation_component_exposes_book_chapters(monkeypatch):
  import requests
  pages = {
    "https://example.com/": '<script src="nav.js"></script><navigation-dropdown></navigation-dropdown><article><h1>Book</h1><p>Intro.</p></article>',
    "https://example.com/nav.js": 'this.innerHTML = `<nav class="chapter-nav"><ol><li><a href="/c/one">One</a></li></ol></nav>`;',
    "https://example.com/c/one": '<article><h1>One</h1><p>Chapter.</p></article>',
  }
  def get(self, url, **kwargs):
    r = requests.Response()
    r.status_code = 200
    r._content = pages[url].encode()
    r.url = url
    return r
  monkeypatch.setattr(requests.Session, "get", get)
  chapters = iter_docusaurus_next(DocusaurusNextOptions("https://example.com/", sleep_s=0))
  assert [c.title for c in chapters] == ["Book", "One"]


def test_redirect_aliases_do_not_duplicate_chapters(monkeypatch):
  import requests
  def get(self, url, **kwargs):
    r = requests.Response()
    r.status_code = 200
    if url == "https://example.com/":
      r._content = b'<main><h1>Index</h1><a href="http://example.com/one">One</a><a href="https://example.com/one">One</a></main>'
      r.url = url
    else:
      r._content = b'<article><h1>One</h1><p>Text</p></article>'
      r.url = "https://example.com/one"
    return r
  monkeypatch.setattr(requests.Session, "get", get)
  chapters = iter_docusaurus_next(DocusaurusNextOptions("https://example.com/", sleep_s=0))
  assert [c.title for c in chapters] == ["Index", "One"]


def test_prose_links_do_not_expand_into_other_books(monkeypatch):
  import requests
  pages = {
    "https://example.com/": '<main><h1>Index</h1><a href="/one">One</a></main>',
    "https://example.com/one": '<article><h1>One</h1><p>This chapter explains its subject at length and includes a citation to <a href="/other-book">another book</a>. That citation is not part of this book.</p></article>',
  }
  def get(self, url, **kwargs):
    r = requests.Response()
    r.status_code = 200
    r._content = pages[url].encode()
    r.url = url
    return r
  monkeypatch.setattr(requests.Session, "get", get)
  chapters = iter_docusaurus_next(DocusaurusNextOptions("https://example.com/", sleep_s=0))
  assert len(chapters) == 2


def test_github_book_index_expands_asciidoc_chapters(monkeypatch):
  import requests
  rendered = {
    "== First\n\nFirst chapter.": "<h1>First</h1><p>First chapter.</p>",
    "== Second\n\nSecond chapter.": "<h1>Second</h1><p>Second chapter.</p>",
  }
  monkeypatch.setattr("docs2epub.source_documents.render_asciidoc", rendered.__getitem__)
  start = "https://github.com/example/book/blob/main/BOOK.md"
  raw = "https://raw.githubusercontent.com/example/book/main/"
  pages = {
    start: (503, "Unavailable"),
    raw + "BOOK.md": (200, "# Book\n\n## [First](first.adoc)\n## [Second](second.adoc)"),
    raw + "first.adoc": (200, "== First\n\nFirst chapter."),
    raw + "second.adoc": (200, "== Second\n\nSecond chapter."),
  }
  def get(self, url, **kwargs):
    status, text = pages[url]
    r = requests.Response()
    r.status_code = status
    r._content = text.encode()
    r.url = url
    return r
  monkeypatch.setattr(requests.Session, "get", get)
  chapters = iter_docusaurus_next(DocusaurusNextOptions(start, sleep_s=0))
  assert [c.title for c in chapters] == ["Book", "First", "Second"]
  assert "First chapter." in chapters[1].html


def test_book_index_uses_dominant_chapter_list():
  from bs4 import BeautifulSoup
  from docs2epub.docusaurus_next import _extract_book_index_urls
  links = "".join(f'<li><a href="/chapter-{i}">Chapter {i}</a></li>' for i in range(12))
  content = BeautifulSoup(f'<main><h1>Index</h1><ol>{links}</ol><h2>Other books</h2><ul><li><a href="/other">Other</a></li></ul></main>', "lxml").main
  urls = _extract_book_index_urls(content, base_url="https://example.com/", start_url="https://example.com/")
  assert len(urls) == 12
  assert "https://example.com/other" not in urls


def test_index_requests_overlap_without_changing_chapter_order_or_session_cookies(monkeypatch):
  from threading import Barrier, Lock
  import requests
  barrier = Barrier(4, timeout=3)
  calls = []
  lock = Lock()
  def get(self, url, **kwargs):
    response = requests.Response()
    response.url = url
    response.status_code = 200
    if url == "https://example.com/":
      self.cookies.set("reader", "session")
      html = '<nav class="menu">' + "".join(f'<a href="/{i}">Chapter {i}</a>' for i in range(4)) + '</nav><article><h1>Index</h1><p>Book introduction.</p></article>'
    else:
      assert self.cookies.get("reader") == "session"
      with lock:
        calls.append(url)
      barrier.wait()
      html = f'<article><h1>Chapter {url[-1]}</h1><p>Chapter text.</p></article>'
    response._content = html.encode()
    return response
  monkeypatch.setattr(requests.Session, "get", get)
  chapters = iter_docusaurus_next(DocusaurusNextOptions("https://example.com/", sleep_s=0))
  assert [chapter.title for chapter in chapters] == ["Index", "Chapter 0", "Chapter 1", "Chapter 2", "Chapter 3"]
  assert len(calls) == 4


def test_index_prefetch_respects_max_pages(monkeypatch):
  import requests
  calls = []
  def get(self, url, **kwargs):
    calls.append(url)
    response = requests.Response()
    response.url = url
    response.status_code = 200
    html = '<nav class="menu">' + "".join(f'<a href="/{i}">Chapter {i}</a>' for i in range(6)) + '</nav><article><h1>Page</h1><p>Book content.</p></article>'
    response._content = html.encode()
    return response
  monkeypatch.setattr(requests.Session, "get", get)
  chapters = iter_docusaurus_next(DocusaurusNextOptions("https://example.com/", sleep_s=0, max_pages=2))
  assert len(chapters) == 2
  assert calls == ["https://example.com/", "https://example.com/0"]


def test_markdown_index_downloads_overlap_and_preserve_chapter_order(monkeypatch):
  from threading import Barrier
  import requests
  barrier = Barrier(4, timeout=3)
  raw = "https://raw.githubusercontent.com/example/book/main/"
  def get(self, url, **kwargs):
    r = requests.Response()
    r.status_code = 200
    r.url = url
    if url == "https://github.com/example/book/blob/main/BOOK.md":
      r.status_code = 503
      text = "Unavailable"
    elif url == raw + "BOOK.md":
      text = "# Book\n\n" + "\n".join(f"## [{i}]({i}.md)" for i in range(4))
    else:
      barrier.wait()
      text = f"# Chapter {url[-4]}\n\nChapter text."
    r._content = text.encode()
    return r
  monkeypatch.setattr(requests.Session, "get", get)
  chapters = iter_docusaurus_next(DocusaurusNextOptions("https://github.com/example/book/blob/main/BOOK.md", sleep_s=0))
  assert [c.title for c in chapters] == ["Book", "Chapter 0", "Chapter 1", "Chapter 2", "Chapter 3"]


def test_nested_markdown_index_does_not_prefetch_past_page_limit(monkeypatch):
  import requests
  raw = "https://raw.githubusercontent.com/example/book/main/"
  pages = {
    "https://github.com/example/book/blob/main/BOOK.md": (503, "Unavailable"),
    raw + "BOOK.md": (200, "# Book\n\n## [Category](category.md)\n## [Unused](unused.md)"),
    raw + "category.md": (200, "# Category\n\n## [Child](child.md)"),
    raw + "child.md": (200, "# Child\n\nBody."),
  }
  calls = []
  def get(self, url, **kwargs):
    calls.append(url)
    status, text = pages[url]
    r = requests.Response()
    r.status_code = status
    r.url = url
    r._content = text.encode()
    return r
  monkeypatch.setattr(requests.Session, "get", get)
  chapters = iter_docusaurus_next(DocusaurusNextOptions("https://github.com/example/book/blob/main/BOOK.md", sleep_s=0, max_pages=3))
  assert [c.title for c in chapters] == ["Book", "Category", "Child"]
  assert raw + "unused.md" not in calls


def test_positive_crawl_delay_keeps_requests_on_the_calling_thread(monkeypatch):
  from threading import get_ident
  import requests
  owner = get_ident()
  events = []
  def get(self, url, **kwargs):
    assert get_ident() == owner
    events.append(("get", url))
    r = requests.Response()
    r.status_code = 200
    r.url = url
    r._content = ('<nav class="menu"><a href="/one">One</a><a href="/two">Two</a></nav>'
                  '<article><h1>Page</h1><p>Body.</p></article>').encode()
    return r
  monkeypatch.setattr(requests.Session, "get", get)
  monkeypatch.setattr("time.sleep", lambda seconds: events.append(("sleep", seconds)))
  chapters = iter_docusaurus_next(DocusaurusNextOptions("https://example.com/", sleep_s=0.25, max_pages=3))
  assert len(chapters) == 3
  assert events == [("get", "https://example.com/"), ("sleep", 0.25),
                    ("get", "https://example.com/one"), ("sleep", 0.25),
                    ("get", "https://example.com/two")]
