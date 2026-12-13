"""Translation backends with an in-process cache and simple concurrency.

Backends:
  - echo      : offline placeholder, returns "[译] " + text (no network)
  - mymemory  : free public API (no key), good enough for the prototype
  - maas      : Huawei Cloud MaaS (OpenAI-compatible); falls back to mymemory when unconfigured
"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List

from .maas import MaasTranslator


class Translator:
    def __init__(self, backend: str = "mymemory", src: str = "en", tgt: str = "zh-CN",
                 timeout: float = 8.0, maas_config=None):
        self.backend = backend
        self.src = src
        self.tgt = tgt
        self.timeout = timeout
        self._cache: Dict[str, str] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=8)
        self._maas = MaasTranslator(maas_config)
        self.requests_count = 0
        self.cache_hit = 0
        self.fail_count = 0

    def _cache_get(self, text: str):
        with self._lock:
            return self._cache.get(text)

    def _cache_put(self, text: str, value: str) -> None:
        with self._lock:
            self._cache[text] = value

    def _translate_one(self, text: str) -> str:
        cached = self._cache_get(text)
        if cached is not None:
            with self._lock:
                self.cache_hit += 1
            return cached
        try:
            if self.backend == "echo":
                out = "[译] " + text
            elif self.backend == "mymemory":
                out = self._mymemory(text)
            elif self.backend == "maas":
                if self._maas.configured:
                    out = self._maas.translate([text], self.src, self.tgt)[0]
                else:
                    out = self._mymemory(text)  # graceful fallback
            else:
                out = text
        except Exception:
            out = text
            with self._lock:
                self.fail_count += 1
        self._cache_put(text, out)
        return out

    def _mymemory(self, text: str) -> str:
        import requests

        params = {"q": text, "langpair": f"{self.src}|{self.tgt}"}
        resp = requests.get(
            "https://api.mymemory.translated.net/get",
            params=params,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        with self._lock:
            self.requests_count += 1
        translated = (data.get("responseData") or {}).get("translatedText") or ""
        return translated.strip() or text

    def translate_batch(self, texts: List[str]) -> List[str]:
        if not texts:
            return []
        uniq: List[str] = []
        seen = set()
        for t in texts:
            if t not in seen:
                seen.add(t)
                uniq.append(t)
        if self.backend == "maas" and self._maas.configured:
            try:
                translated = self._maas.translate(uniq, self.src, self.tgt)
                mapping = dict(zip(uniq, translated))
                for t in uniq:
                    self._cache_put(mapping.get(t, t), mapping.get(t, t))
                return [mapping.get(t, t) for t in texts]
            except Exception:
                with self._lock:
                    self.fail_count += 1
                # fall through to per-item (mymemory/echo) below
        results = list(self._pool.map(self._translate_one, uniq))
        mapping = dict(zip(uniq, results))
        return [mapping.get(t, t) for t in texts]
