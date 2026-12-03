from threading import Barrier, Lock, get_ident

import requests

from docs2epub.http import fetch_responses


def test_fetches_overlap_with_bounded_workers_and_keep_input_order(monkeypatch):
  barrier = Barrier(3, timeout=3)
  lock = Lock()
  active = 0
  peak = 0
  owners = {}
  closed = []

  class Session:
    def __init__(self):
      self.headers = {}
      self.owner = get_ident()
      owners[id(self)] = self.owner

    def get(self, url, *, timeout):
      nonlocal active, peak
      assert get_ident() == self.owner
      assert self.headers["User-Agent"] == "test-agent"
      assert timeout == 7
      with lock:
        active += 1
        peak = max(peak, active)
      barrier.wait()
      with lock:
        active -= 1
      response = requests.Response()
      response.status_code = 200
      response.url = url
      response._content = url.encode()
      return response

    def close(self):
      closed.append(id(self))

  monkeypatch.setattr("docs2epub.http.requests.Session", Session)
  urls = [f"https://example.com/{i}" for i in range(9)]
  results = list(fetch_responses(urls, headers={"User-Agent": "test-agent"}, timeout=7, max_workers=3))
  assert [url for url, response in results] == urls
  assert [response.text for url, response in results] == urls
  assert peak == 3
  assert len(owners) == 3
  assert set(closed) == set(owners)


def test_one_failed_request_does_not_discard_other_responses(monkeypatch):
  class Session:
    headers = {}
    def get(self, url, *, timeout):
      if url.endswith("bad"):
        raise requests.Timeout("unavailable")
      response = requests.Response()
      response.status_code = 200
      response._content = b"ok"
      return response
    def close(self):
      pass
  monkeypatch.setattr("docs2epub.http.requests.Session", Session)
  results = list(fetch_responses(["https://example.com/bad", "https://example.com/good"]))
  assert isinstance(results[0][1], requests.Timeout)
  assert results[1][1].text == "ok"


def test_prefetch_window_is_lazy_and_closes_on_early_stop(monkeypatch):
  created = []
  closed = []
  requested_inputs = []
  class Session:
    def __init__(self):
      self.headers = {}
      created.append(self)
    def get(self, url, *, timeout):
      response = requests.Response()
      response.status_code = 200
      response._content = b"ok"
      return response
    def close(self):
      closed.append(self)
  def urls():
    for i in range(100):
      requested_inputs.append(i)
      yield f"https://example.com/{i}"
  monkeypatch.setattr("docs2epub.http.requests.Session", Session)
  responses = fetch_responses(urls(), max_workers=3)
  assert next(responses)[0] == "https://example.com/0"
  assert requested_inputs == [0, 1, 2]
  responses.close()
  assert closed == created
