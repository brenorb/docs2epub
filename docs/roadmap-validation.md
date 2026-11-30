# Roadmap validation

Validated on 2026-11-30 against all 12 URLs in [ROADMAP.md](../ROADMAP.md).

All sources were crawled without a page limit. Counts include the index or cover when it is a source chapter. A single-page book is represented as one chapter.

| Source | Chapters | EPUB2 | EPUB3 |
|---|---:|---|---|
| [Pyodide](https://pyodide.org/en/stable/) | 53 | Passed | Passed |
| [Agent Skills](https://agentskills.io/) | 9 | Passed | Passed |
| [Trunk-Based Development](https://trunkbaseddevelopment.com/) | 29 | Passed | Passed |
| [How to Win Friends and Influence People](https://socialskillswisdom.com/) | 46 | Passed | Passed |
| [The Book of Pook](https://bookofpook.com/) | 72 | Passed | Passed |
| [Getting Real](https://basecamp.com/gettingreal) | 92 | Passed | Passed |
| [Shape Up](https://basecamp.com/shapeup) | 24 | Passed | Passed |
| [RLHF Book](https://rlhfbook.com/) | 21 | Passed | Passed |
| [Ultra-Scale Playbook](https://huggingface.co/spaces/nanotron/ultrascale-playbook) | 1 | Passed | Passed |
| [Python for Data Analysis](https://wesmckinney.com/book/) | 17 | Passed | Passed |
| [Mastering Bitcoin](https://github.com/bitcoinbook/bitcoinbook/blob/develop/BOOK.md) | 19 | Passed | Passed |
| [Logic and Proof](https://leanprover-community.github.io/logic_and_proof/) | 25 | Passed | Passed |

The crawl produced 408 source chapters and 24 EPUBs.

## Checks

- 141 tests passed with native Pandoc available on PATH.
- The installed wheel passed the CLI end-to-end check with local HTTP fixtures, EPUB2/EPUB3, images, internal links, JSON, binary stdout, dry run, timeouts, and preservation of existing output on failure.
- All generated EPUB ZIP archives passed CRC checks and contained the EPUB mimetype.
- All 35,330 source content blocks of at least 60 normalized characters matched the generated text. The comparison inspected paragraphs, preformatted code, list items, and definition terms in every chapter, including footnotes. Image alternative text was included for comparison with rendered equations.
- Every local hyperlink destination and fragment existed in the resulting EPUBs.
- Every referenced image was embedded and its archive path existed.
- The wheel and source distribution built successfully.

## Source handling

Chapter discovery covers sidebars, category indexes, standalone book indexes, Next navigation, literal navigation markup in local JavaScript components, and a primary iframe in a short application shell.

GitHub Markdown indexes can lead to Markdown and AsciiDoc chapters. AsciiDoc includes are fetched recursively within the source directory before conversion. Local file includes and source-controlled commands are blocked.

EPUB2 preserves API definition anchors through Pandoc, namespaces chapter IDs, retains footnotes, and renders supported Sphinx and Distill equations as offline images. Unsupported equations retain their source text and produce a warning.

Heading and figure fragments are repaired only when their destination is unambiguous. References to sections absent from the source chapter retain their original web destination rather than becoming broken local links.

## Scope and limitations

This was automated conversion and structural/content validation of the sources available on the validation date. JavaScript interactions and animations are outside the static EPUB representation. No physical Kindle or real SMTP delivery was used for validation. SMTP behavior was tested with deterministic offline doubles.

Generated EPUBs and build artifacts were kept outside the repository. The five integrated development branches were removed after confirming their commits were ancestors of the published main branch.
