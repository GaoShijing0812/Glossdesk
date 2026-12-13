"""Huawei Cloud MaaS (ModelArts Studio) translation client - OpenAI-compatible chat API.

Config resolution: explicit MaasConfig  >  environment variables.
Env: GLOSSDESK_MAAS_ENDPOINT, GLOSSDESK_MAAS_API_KEY, GLOSSDESK_MAAS_MODEL, GLOSSDESK_MAAS_TIMEOUT
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class MaasConfig:
    endpoint: str = ""
    api_key: str = ""
    model: str = "pangu"
    timeout: float = 20.0

    @classmethod
    def from_env(cls) -> "MaasConfig":
        return cls(
            endpoint=os.environ.get("GLOSSDESK_MAAS_ENDPOINT", "").strip(),
            api_key=os.environ.get("GLOSSDESK_MAAS_API_KEY", "").strip(),
            model=os.environ.get("GLOSSDESK_MAAS_MODEL", "pangu").strip() or "pangu",
            timeout=float(os.environ.get("GLOSSDESK_MAAS_TIMEOUT", "20")),
        )

    @property
    def configured(self) -> bool:
        return bool(self.endpoint and self.api_key)


class MaasTranslator:
    def __init__(self, config: Optional[MaasConfig] = None):
        self.cfg = config or MaasConfig.from_env()

    @property
    def configured(self) -> bool:
        return self.cfg.configured

    def _url(self) -> str:
        url = self.cfg.endpoint.rstrip("/")
        if not url.endswith("/chat/completions"):
            url = url + "/chat/completions"
        return url

    def _headers(self) -> dict:
        return {"Authorization": "Bearer " + self.cfg.api_key, "Content-Type": "application/json"}

    def test_connection(self):
        try:
            out = self.translate(["Hello"], "en", "zh")
            return True, "OK: " + (out[0] if out else "")
        except Exception as exc:  # noqa: BLE001
            return False, str(exc)

    def translate(self, texts: List[str], src: str = "en", tgt: str = "zh") -> List[str]:
        if not self.configured:
            raise RuntimeError("MaaS 未配置：请填写 Endpoint 与 API Key（或设置环境变量）")

        import requests

        system = (
            "You are a professional UI localizer. Translate each line from "
            f"{src} to {tgt}. Keep proper nouns, code, paths and numbers unchanged. "
            "Return ONLY a JSON array of strings with the same order and length, no extra text."
        )
        user = json.dumps({"lines": texts}, ensure_ascii=False)
        payload = {
            "model": self.cfg.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0,
        }
        resp = requests.post(self._url(), headers=self._headers(), json=payload, timeout=self.cfg.timeout)
        if resp.status_code >= 400:
            raise RuntimeError(f"MaaS HTTP {resp.status_code}: {resp.text[:200]}")
        content = resp.json()["choices"][0]["message"]["content"]
        return self._parse(content, len(texts), texts)

    @staticmethod
    def _parse(content: str, expected: int, fallback: List[str]) -> List[str]:
        text = (content or "").strip()
        if text.startswith("```"):
            text = re.sub(r"^```[a-zA-Z]*", "", text).strip()
            if text.endswith("```"):
                text = text[:-3].strip()
        try:
            data = json.loads(text)
            if isinstance(data, list) and len(data) == expected:
                return [str(x) for x in data]
        except Exception:
            pass
        match = re.search(r"\[.*\]", text, re.S)
        if match:
            try:
                data = json.loads(match.group(0))
                if isinstance(data, list) and len(data) == expected:
                    return [str(x) for x in data]
            except Exception:
                pass
        lines = [ln.strip(" -\t") for ln in text.splitlines() if ln.strip()]
        if len(lines) == expected:
            return lines
        return fallback
