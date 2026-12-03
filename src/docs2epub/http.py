"""Bounded, ordered downloads with one connection pool per worker."""
from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from threading import local

import requests


def fetch_responses(
  urls: Iterable[str],
  *,
  headers: Mapping[str, str] | None = None,
  cookies: requests.cookies.RequestsCookieJar | None = None,
  timeout: float = 30,
  max_workers: int = 4,
) -> Iterator[tuple[str, requests.Response | requests.RequestException]]:
  if max_workers < 1:
    raise ValueError("max_workers must be positive")
  worker = local()
  sessions: list[requests.Session] = []

  def fetch(url: str) -> requests.Response | requests.RequestException:
    if not hasattr(worker, "session"):
      worker.session = requests.Session()
      worker.session.headers.update(headers or {})
      if cookies is not None:
        worker.session.cookies.update(cookies)
      sessions.append(worker.session)
    try:
      return worker.session.get(url, timeout=timeout)
    except requests.RequestException as exc:
      return exc

  pending = deque()
  remaining = iter(urls)
  executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="docs2epub-http")
  try:
    for url in remaining:
      pending.append((url, executor.submit(fetch, url)))
      if len(pending) == max_workers:
        break
    while pending:
      url, future = pending.popleft()
      result = future.result()
      yield url, result
      next_url = next(remaining, None)
      if next_url is not None:
        pending.append((next_url, executor.submit(fetch, next_url)))
  finally:
    for _, future in pending:
      future.cancel()
    executor.shutdown(wait=True, cancel_futures=True)
    for session in sessions:
      session.close()
