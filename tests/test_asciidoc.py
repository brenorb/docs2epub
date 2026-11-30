from docs2epub.source_documents import render_asciidoc
import pytest


def test_asciidoc_preserves_headings_code_and_images():
  import shutil
  if not shutil.which("pandoc"):
    pytest.skip("Pandoc not available on PATH")
  html = render_asciidoc('== Introduction\n\nA *bold* paragraph.\n\n----\nx = 1\n----\n\nimage::images/example.png[Example]\n')
  assert "Introduction</h1>" in html
  assert "<strong>bold</strong>" in html
  assert "x = 1" in html and "<pre" in html
  assert 'images/example.png' in html


def test_asciidoc_cannot_include_local_files(tmp_path):
  secret = tmp_path / "private.txt"
  secret.write_text("PRIVATE_SENTINEL")
  with pytest.raises(RuntimeError, match="includes must be expanded"):
    render_asciidoc(f"== Book\n\ninclude::{secret}[]\n")


def test_remote_includes_expand_inside_source_directory():
  from docs2epub.source_documents import expand_asciidoc_includes
  pages = {"https://example.com/book/meta/intro.adoc": "Intro text."}
  source = expand_asciidoc_includes("== Book\n\ninclude::meta/intro.adoc[]",
                                   "https://example.com/book/BOOK.adoc", pages.__getitem__)
  assert source.endswith("Intro text.")


def test_remote_include_cannot_escape_source_directory():
  from docs2epub.source_documents import expand_asciidoc_includes
  with pytest.raises(RuntimeError, match="outside"):
    expand_asciidoc_includes("include::../../secret[]", "https://example.com/book/BOOK.adoc",
                            lambda url: pytest.fail("must not fetch"))
