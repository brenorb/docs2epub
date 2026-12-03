# Hot-path concurrency audit

Reviewed on 2026-12-03 across the package entry points, crawler, EPUB builders,
asset processing, source conversion, equation rendering, Pandoc installation,
SMTP delivery, and CLI end-to-end script.

The runtime contains no async functions or await chains. Its network work uses
synchronous Requests calls. Independent downloads now run in a bounded thread
pool through the existing synchronous entry points.

| Path | Finding and result |
|---|---|
| EPUB2 image collection | Unique image URLs are prefetched with up to four concurrent requests before HTML cleanup. Parsed HTML is reused. Temporary source trees are released before document assembly. |
| EPUB3 image collection | The same bounded asset prefetch runs across all chapters. Images are converted, cached, embedded, and ordered on the calling thread. |
| Indexed HTML crawl | Known pages are downloaded in batches of up to four when the crawl delay is zero. Results are consumed in index order. The remaining page budget bounds each batch. |
| GitHub, llms.txt, and Markdown indexes | Independent document downloads overlap in unrestricted zero-delay crawls. Nested traversal retains its existing chapter order. Already consumed Markdown targets are skipped before issuing another request. |
| Page-limited Markdown crawl | Requests are made as needed. A downloaded index can introduce children before its siblings, so prefetching siblings could exceed the page budget. |
| Positive crawl delays | Page requests remain on the calling thread and preserve the configured delay. |
| Next navigation, redirects, canonical pages, and iframe discovery | Each request identifies the next target or determines the document scope. These dependencies retain their request order. |
| Recursive AsciiDoc includes | The fetch callback retains recursive include order, relative URL context, cycle checks, and source-directory validation. |
| AsciiDoc conversion | The AsciiDoc subprocess produces the DocBook consumed by Pandoc. The two subprocesses have a direct data dependency. |
| Equation rendering | Formula deduplication and batched MathML generation already avoid per-equation Pandoc calls. Rendering and DOM changes stay on the calling thread. |
| Pandoc installation and final conversion | Download, checksum verification, extraction, executable validation, and atomic installation depend on preceding results. EPUB assembly consumes prepared documents and assets. |
| SMTP and output publication | TLS setup precedes authentication and sending. Delivery follows successful atomic EPUB publication. |

## Concurrency constraints

- At most four requests are active or scheduled in each download window.
- Each worker owns a reusable Requests session. Crawler headers and session cookies are copied into worker sessions, and returned cookies are merged when responses are consumed.
- Responses are yielded in input order, including request failures.
- Pending work is cancelled where possible and sessions are closed after workers finish, including early iterator closure.
- Image cache writes, conversions, and EPUB/DOM mutations run on the calling thread.
- Both successful and failed image downloads are cached by URL.
- Explicitly supplied image sessions retain their original calling-thread behavior because custom session state cannot be safely shared or generically cloned.
- The public conversion functions and CLI remain synchronous.

## Validation

Deterministic offline tests use thread barriers to prove overlap and worker
bounds without timing-based speed assertions. They cover both EPUB builders,
duplicate and failed assets, disabled images, response ordering, cookie
propagation, lazy scheduling, early cleanup, nested indexes, strict page limits,
positive crawl delays, and the existing crawler/conversion contracts.

The native Pandoc CLI end-to-end check covers EPUB2/EPUB3 output, embedded images
and links, JSON and binary output, dry runs, timeouts, existing-file recovery,
and closed stdout pipes.
