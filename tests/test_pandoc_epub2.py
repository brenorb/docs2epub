from pathlib import Path
from types import SimpleNamespace

import pytest

from docs2epub.model import Chapter
from docs2epub.pandoc_epub2 import PandocEpub2Options, build_epub2_with_pandoc


def test_build_epub2_sets_resource_path_and_cwd(monkeypatch, tmp_path):
  monkeypatch.setattr("docs2epub.pandoc.shutil.which", lambda _: "/usr/bin/pandoc")

  captured: dict[str, object] = {}

  class Proc:
    returncode = 0
    stderr = ""
    stdout = ""

  def fake_run(cmd, **kwargs):
    captured["cmd"] = cmd
    captured["cwd"] = kwargs.get("cwd")
    return Proc()

  monkeypatch.setattr("docs2epub.pandoc_epub2.subprocess.run", fake_run)

  out_file = tmp_path / "out.epub"
  build_epub2_with_pandoc(
    chapters=[Chapter(index=1, title="One", url="https://example.com/docs", html="<p>body</p>")],
    out_file=out_file,
    title="Book",
    author="Author",
    language="en",
    publisher=None,
    identifier=None,
    verbose=False,
    options=PandocEpub2Options(),
  )

  cmd = captured["cmd"]
  cwd = captured["cwd"]

  assert isinstance(cmd, list)
  assert "--resource-path" in cmd
  idx = cmd.index("--resource-path")
  assert str(cwd) == cmd[idx + 1]
  assert any(str(part).startswith("chapter_") and str(part).endswith(".html") for part in cmd)


def test_build_epub2_uses_absolute_output_path(monkeypatch, tmp_path):
  monkeypatch.setattr("docs2epub.pandoc.shutil.which", lambda _: "/usr/bin/pandoc")

  captured: dict[str, object] = {}

  class Proc:
    returncode = 0
    stderr = ""
    stdout = ""

  def fake_run(cmd, **kwargs):
    captured["cmd"] = cmd
    captured["cwd"] = kwargs.get("cwd")
    return Proc()

  monkeypatch.setattr("docs2epub.pandoc_epub2.subprocess.run", fake_run)

  old_cwd = Path.cwd()
  try:
    import os

    os.chdir(tmp_path)
    build_epub2_with_pandoc(
      chapters=[Chapter(index=1, title="One", url="https://example.com/docs", html="<p>body</p>")],
      out_file="book.epub",
      title="Book",
      author="Author",
      language="en",
      publisher=None,
      identifier=None,
      verbose=False,
      options=PandocEpub2Options(),
    )
  finally:
    os.chdir(old_cwd)

  cmd = captured["cmd"]
  assert isinstance(cmd, list)
  out_idx = cmd.index("-o")
  assert cmd[out_idx + 1] == str((tmp_path / "book.epub").resolve())


def test_build_epub2_raises_when_pandoc_is_missing(monkeypatch, tmp_path):
  monkeypatch.setattr("docs2epub.pandoc.shutil.which", lambda _: None)
  def missing_pandoc():
    raise RuntimeError("pandoc not found")

  monkeypatch.setattr("docs2epub.pandoc_epub2.ensure_pandoc", missing_pandoc)

  with pytest.raises(RuntimeError, match="pandoc not found"):
    build_epub2_with_pandoc(
      chapters=[Chapter(index=1, title="One", url="https://example.com/docs", html="<p>body</p>")],
      out_file=tmp_path / "out.epub",
      title="Book",
      author="Author",
      language="en",
      publisher=None,
      identifier=None,
      verbose=False,
      options=PandocEpub2Options(),
    )


def test_build_epub2_uses_automatically_installed_pandoc(monkeypatch, tmp_path):
  monkeypatch.setattr("docs2epub.pandoc.shutil.which", lambda _: None)
  bundled_path = str(tmp_path / "package" / "pandoc")
  monkeypatch.setattr("docs2epub.pandoc_epub2.ensure_pandoc", lambda: bundled_path)
  captured = {}

  def fake_run(cmd, **kwargs):
    captured["cmd"] = cmd
    return SimpleNamespace(returncode=0, stderr="", stdout="")

  monkeypatch.setattr("docs2epub.pandoc_epub2.subprocess.run", fake_run)
  build_epub2_with_pandoc(
    chapters=[Chapter(index=1, title="One", url="https://example.com/docs", html="<p>body</p>")],
    out_file=tmp_path / "out.epub",
    title="Book",
    author="Author",
    language="en",
    publisher=None,
    identifier=None,
    verbose=False,
  )
  assert captured["cmd"][0] == bundled_path


def test_build_epub2_summarizes_duplicate_and_missing_resource_warnings(monkeypatch, tmp_path, capsys):
  monkeypatch.setattr("docs2epub.pandoc.shutil.which", lambda _: "/usr/bin/pandoc")

  class Proc:
    returncode = 0
    stdout = ""
    stderr = "\n".join(
      [
        "[WARNING] Duplicate identifier: foo",
        "[WARNING] Duplicate identifier: bar",
        "[WARNING] Could not fetch resource https://example.com/a.png",
      ]
    )

  monkeypatch.setattr("docs2epub.pandoc_epub2.subprocess.run", lambda *args, **kwargs: Proc())

  out_file = tmp_path / "out.epub"
  build_epub2_with_pandoc(
    chapters=[Chapter(index=1, title="One", url="https://example.com/docs", html="<p>body</p>")],
    out_file=out_file,
    title="Book",
    author="Author",
    language="en",
    publisher=None,
    identifier=None,
    verbose=False,
    options=PandocEpub2Options(),
  )

  streams = capsys.readouterr()
  assert streams.out == ""
  output = streams.err
  assert "pandoc warnings: 3" in output
  assert "Duplicate identifier: 2" in output
  assert "Missing resources: 1" in output


def test_build_epub2_rewrites_internal_links_to_book_chapters(monkeypatch, tmp_path):
  monkeypatch.setattr("docs2epub.pandoc.shutil.which", lambda _: "/usr/bin/pandoc")

  captured: dict[str, str] = {}

  class Proc:
    returncode = 0
    stderr = ""
    stdout = ""

  def fake_run(cmd, **kwargs):
    cwd = Path(kwargs["cwd"])
    captured["chapter_1"] = (cwd / "chapter_0001.html").read_text(encoding="utf-8")
    return Proc()

  monkeypatch.setattr("docs2epub.pandoc_epub2.subprocess.run", fake_run)

  out_file = tmp_path / "out.epub"
  build_epub2_with_pandoc(
    chapters=[
      Chapter(
        index=1,
        title="Intro",
        url="https://example.com/docs/intro",
        html='<p><a href="https://example.com/docs/next#frag">Next section</a></p>',
      ),
      Chapter(
        index=2,
        title="Next",
        url="https://example.com/docs/next",
        html='<h2 id="frag">Frag</h2><p>Body</p>',
      ),
    ],
    out_file=out_file,
    title="Book",
    author="Author",
    language="en",
    publisher=None,
    identifier=None,
    verbose=False,
    options=PandocEpub2Options(),
  )

  assert 'href="#docs2epub-ch2-a2"' in captured["chapter_1"]


def test_epub2_preserves_sphinx_content_with_real_pandoc(tmp_path, monkeypatch):
  import posixpath
  from urllib.parse import urlsplit
  from zipfile import ZipFile

  from bs4 import BeautifulSoup

  import shutil

  pandoc = shutil.which("pandoc")
  if not pandoc:
    pytest.skip("Pandoc not available on PATH")
  monkeypatch.setattr("docs2epub.pandoc_epub2.ensure_pandoc", lambda: pandoc)

  chapters = [
    Chapter(1, "Contents", "https://example.org/book/", r'''
      <div id="contents"><h1>Contents<a class="headerlink" href="#contents">¶</a></h1>
      <a href="proof.html#example">Jump to proof</a>
      <a href="proof.html">Jump to chapter</a>
      <a href="manual.pdf">Official PDF</a></div>
    '''),
    Chapter(2, "Proof", "https://example.org/book/proof.html", r'''
      <div id="proof"><h1>Proof</h1>
      <div id="example"><h2>Example</h2>
      <div class="highlight-lean"><pre><span>example : True := by</span>
  <span>trivial</span>
</pre></div>
      <p>For <span class="math notranslate nohighlight">\(\frac{x}{y}\)</span>:</p>
      <div class="math notranslate nohighlight">\[g(i) = \begin{cases}f(i) &amp; \mbox{if $i &lt; n$} \\ f(0) &amp; \mbox{otherwise.}\end{cases}\]</div>
      <a href="index.html#contents">Back to contents</a>
      <a href="https://live.lean-lang.org/#code=example" target="_blank">try it!</a></div></div>
    '''),
  ]
  output = tmp_path / "book.epub"
  build_epub2_with_pandoc(
    chapters=chapters, out_file=output, title="Fixture", author="Test",
    language="en", publisher=None, identifier=None, verbose=False,
  )
  with ZipFile(output) as book:
    documents = {
      p: BeautifulSoup(book.read(p), "xml") for p in book.namelist()
      if p.endswith(".xhtml")
    }
    links = {
      a.get_text(strip=True): (p, a["href"])
      for p, doc in documents.items() for a in doc.select("a[href]")
    }
    for label in ("Jump to proof", "Jump to chapter", "Back to contents"):
      p, href = links[label]
      u = urlsplit(href)
      target = posixpath.normpath(posixpath.join(posixpath.dirname(p), u.path)) if u.path else p
      assert not u.netloc and target in documents
      assert documents[target].find(id=u.fragment)
    assert links["Official PDF"][1] == "https://example.org/book/manual.pdf"
    assert links["try it!"][1] == "https://live.lean-lang.org/#code=example"
    code = [p.get_text().rstrip("\n") for doc in documents.values() for p in doc.find_all("pre")]
    assert code == ["example : True := by\n  trivial"]
    images = [(p, img) for p, doc in documents.items() for img in doc.select("img")]
    assert len(images) == 2
    assert any(img.get("alt") == r"\frac{x}{y}" for _, img in images)
    for p, img in images:
      asset = posixpath.normpath(posixpath.join(posixpath.dirname(p), img["src"]))
      assert book.read(asset).startswith(b"\x89PNG\r\n\x1a\n")


def test_epub2_preserves_definition_list_anchor_with_real_pandoc(tmp_path):
  import shutil
  from zipfile import ZipFile
  from bs4 import BeautifulSoup
  if not shutil.which("pandoc"):
    pytest.skip("Pandoc not available on PATH")
  out = tmp_path / "api.epub"
  build_epub2_with_pandoc(
    chapters=[
      Chapter(1, "Intro", "https://example.com/intro", '<p><a href="/api#function">API function</a></p>'),
      Chapter(2, "API", "https://example.com/api", '<dl><dt id="function">function()</dt><dd><p>Details.</p></dd></dl>'),
    ], out_file=out, title="Book", author="Author", language="en",
    publisher=None, identifier=None, verbose=False,
  )
  import posixpath
  from urllib.parse import urlsplit
  with ZipFile(out) as z:
    docs = {n: BeautifulSoup(z.read(n), "xml") for n in z.namelist() if n.endswith(".xhtml")}
    source, link = next((n, a) for n, d in docs.items() for a in d.select("a[href]") if a.get_text() == "API function")
    u = urlsplit(link["href"])
    target = posixpath.normpath(posixpath.join(posixpath.dirname(source), u.path)) if u.path else source
    assert docs[target].find(id=u.fragment) is not None


def test_epub2_keeps_footnote_text_with_real_pandoc(tmp_path):
  import shutil
  from zipfile import ZipFile
  if not shutil.which("pandoc"):
    pytest.skip("Pandoc not available on PATH")
  out = tmp_path / "notes.epub"
  html = '<p>Main text<a href="#fn1" id="fnref1" class="footnote-ref" role="doc-noteref"><sup>1</sup></a></p><section class="footnotes" role="doc-endnotes"><ol><li id="fn1"><p>FOOTNOTE_SENTINEL Detailed explanation of this reference.<a href="#fnref1" role="doc-backlink">↩</a></p></li></ol></section>'
  build_epub2_with_pandoc(chapters=[Chapter(1, "Notes", "https://example.com/book", html)],
    out_file=out, title="Book", author="Author", language="en", publisher=None, identifier=None, verbose=False)
  with ZipFile(out) as z:
    assert any(b"FOOTNOTE_SENTINEL" in z.read(n) for n in z.namelist() if n.endswith(".xhtml"))
