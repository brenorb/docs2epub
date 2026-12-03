# docs2epub

Turn documentation sites into an EPUB (Kindle-friendly).

Sources can expose a sidebar, a chapter index, or **Next** navigation. Static
navigation markup in local JavaScript components and books hosted in a primary
iframe are also supported. GitHub Markdown book indexes can link to Markdown
or AsciiDoc chapters. AsciiDoc includes are fetched within the source directory;
local file includes and executable source directives are blocked.

Image downloads use up to four concurrent requests and share a per-book cache.
With `--sleep-s 0`, indexed HTML pages and unrestricted Markdown crawls also use
up to four concurrent requests while retaining chapter order. The default crawl
delay is honored. Page-limited Markdown traversal fetches each page as needed
because an index may introduce nested chapters before its siblings.

When multiple scraped pages link to each other, docs2epub rewrites those links to stay inside the generated EPUB.
Both EPUB2 and EPUB3 preserve paragraph blocks declared with `data-as="p"`, so
headings remain separate from the following text on documentation frontends.

EPUB2 keeps preformatted code indentation and links to chapter sections after Pandoc
splits the book. It renders TeX equations marked up by Sphinx and similar sites as
embedded images, so they work without an internet connection. Equation rendering
is local; `--no-images` still keeps equations. Unsupported equations retain their
original TeX and cause a warning rather than losing content.

## Install (dev)

This project uses Python 3.12+.

```bash
uv sync
uv run docs2epub --help
```

## Usage

Run `docs2epub` for a short introduction, `docs2epub --help` for examples and
all options, or `docs2epub --version` to identify the installed distribution.
Help remains available even when other options are invalid. Long option names
must be written in full, so scripts do not depend on ambiguous abbreviations.

Use `-o` or `--output` as the standard spelling for the output path; `--out`
and the positional output path remain supported. Page requests time out after
30 seconds by default; set `--timeout SECONDS` to change that limit. Invalid
URLs, page limits, delays, and timeouts fail before any network work starts.
Timeouts and inter-page delays are capped at 86400 seconds (one day) to reject
values that cannot be represented safely by networking and sleep APIs.
By default, there is no page limit; use `--max-pages N` with a positive integer
to cap the crawl. `--sleep-s SECONDS` sets the delay between page requests
(default: `0.5`, range: `0` through `86400`; `0` disables the delay).

Progress and Pandoc warnings go to stderr; stdout contains the result. For
scripts, `--json` prints a JSON summary with `ok`, `output`, `pages`,
`size_bytes`, and `format`. Use `-q` / `--quiet` to hide progress while keeping
the result and errors. `Ctrl-C` exits with status 130 and no traceback.
Conversion failures leave an existing destination EPUB intact: completed
output replaces the destination atomically.

Use `-` as the destination to stream binary EPUB bytes to stdout. Redirect or
pipe this stream; writing binary data directly to a terminal is rejected.
Binary stdout and the `--json` summary cannot be combined. A dry run (`-n` /
`--dry-run`) describes the conversion without scraping, downloading Pandoc,
or creating output files. Existing files are atomically replaced on success.

```bash
docs2epub https://example.com/docs book.epub --json > result.json
docs2epub https://example.com/docs book.epub --quiet
docs2epub https://example.com/docs - > book.epub
docs2epub https://example.com/docs book.epub --dry-run
```

See [CLI behavior and design decisions](docs/cli-design.md) for stream,
exit-code, compatibility, and configuration contracts.

Links to pages included in the book stay inside the EPUB, including title
fragments whose duplicate heading text is removed. Pandoc resolves EPUB2 chapter
anchors to the final XHTML paths. EPUB3 links use the chapter XHTML files directly.

### uvx (no install)

EPUB2 uses an existing `pandoc` on your PATH when available. Otherwise,
docs2epub automatically downloads Pandoc 3.12.1 from its official GitHub release,
verifies the archive's SHA-256 checksum, and caches the native executable for
future runs. No separate Homebrew or system installation is required.
The first EPUB2 run needs internet access; subsequent runs reuse the cache.
Automatic installation supports macOS and Linux on Intel/AMD 64-bit and ARM64,
and Windows on Intel/AMD 64-bit. Other platforms can install Pandoc manually
or use `--format epub3`, which uses ebooklib without downloading Pandoc.
Set `DOCS2EPUB_CACHE_DIR` to override the default OS user cache directory.

```bash
uvx docs2epub \
  https://www.techinterviewhandbook.org/software-engineering-interview-guide/ \
  tech-interview-handbook.epub

# Optional (override inferred metadata)
uvx docs2epub \
  https://www.techinterviewhandbook.org/software-engineering-interview-guide/ \
  tech-interview-handbook.epub \
  --title "Tech Interview Handbook" \
  --author "Yangshun Tay"

# Optional: skip images
uvx docs2epub \
  https://www.techinterviewhandbook.org/software-engineering-interview-guide/ \
  tech-interview-handbook.epub \
  --no-images
```

### Docusaurus “Next” crawl

```bash
# Default output is EPUB2 (Kindle-friendly) via pandoc
uv run docs2epub \
  --start-url "https://www.techinterviewhandbook.org/software-engineering-interview-guide/" \
  --out "dist/tech-interview-handbook.epub" \
  --title "Tech Interview Handbook" \
  --author "Yangshun Tay"

# Optional: build EPUB3 (ebooklib)
uv run docs2epub \
  --format epub3 \
  --start-url "https://www.techinterviewhandbook.org/software-engineering-interview-guide/" \
  --out "dist/tech-interview-handbook.epub" \
  --title "Tech Interview Handbook" \
  --author "Yangshun Tay"
```

## Optional Kindle email delivery

Add `-k reader@kindle.com` (aliases `--kindle` and `--kindle-email`) to
send the generated EPUB as an attachment. The default remains the existing
Kindle-friendly EPUB2 conversion and metadata. No SMTP configuration is read
unless email delivery is requested.

Configure your SMTP provider through environment variables:

```bash
export DOCS2EPUB_SMTP_HOST=smtp.example.com
export DOCS2EPUB_SMTP_FROM=sender@example.com
export DOCS2EPUB_SMTP_USER=your-smtp-user
# Set DOCS2EPUB_SMTP_PASSWORD through your shell or secret manager.
uvx docs2epub https://example.com/docs book.epub -k reader@kindle.com
```

`DOCS2EPUB_SMTP_SECURITY` defaults to `starttls` with port 587. Set it to
`ssl` for implicit TLS with default port 465. Override either port using
`DOCS2EPUB_SMTP_PORT`. Certificate verification is enabled in both modes.
The user and password must be supplied together; leave both unset for a
provider that accepts authenticated-network relaying over TLS.

Use your own Kindle address and add the `DOCS2EPUB_SMTP_FROM` address to
Amazon's approved personal-document email list. Successful output means the
SMTP server accepted the message; it does not confirm Amazon conversion or
device delivery. If sending fails, the EPUB remains at the printed local path
and the command exits with an error. A Gmail API transport is future work.

## Roadmap

- Add additional discovery strategies: `sitemap.xml`, sidebar parsing, and explicit link lists.
- Optional Gmail API transport for Kindle email delivery.
