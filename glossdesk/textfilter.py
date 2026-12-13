"""Decide which OCR text blocks should be translated.

Rules (skip = do NOT translate / do NOT cover):
- text already contains Chinese (already localized)
- URLs / domains / file paths / file names with extensions
- code-ish text (brackets, operators) and bare identifiers (snake_case, camelCase, SCREAM_CASE, with digits)
- known technical terms / brands / acronyms
- user-supplied blocklist words
"""
from __future__ import annotations

import os
import re
from typing import Iterable, List, Optional

CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
URL_RE = re.compile(r"https?://|www\.", re.IGNORECASE)
DOMAIN_RE = re.compile(r"\b[\w\-]+\.(com|cn|org|net|io|dev|ai|app|edu|gov)\b", re.IGNORECASE)
PATH_RE = re.compile(
    r"[A-Za-z]:[\\/]|\\\\|(?:^|\s)/[^\s]+/|"
    r"\b[\w.\-]+\.(py|js|ts|tsx|jsx|json|png|jpg|jpeg|gif|svg|txt|md|log|exe|dll|"
    r"zip|rar|7z|html|css|csv|xml|yaml|yml|ini|cfg|conf|sh|bat|ps1|ipynb|pdf|lock)\b",
    re.IGNORECASE,
)
CODE_HINT = set("{}[]();=<>|`$#@~^\\")
CAMEL_RE = re.compile(r"^[a-z]+[A-Z][A-Za-z0-9]*$")
SCREAM_RE = re.compile(r"^[A-Z][A-Z0-9_\-]{1,}$")
ALPHA_TOKEN_RE = re.compile(r"^[A-Za-z][A-Za-z'\-\.]*$")

TECH_TERMS = {
    "docker", "python", "node", "node.js", "nodejs", "npm", "nvidia", "openmv", "rpi", "raspberry",
    "git", "github", "gitlab", "gitee", "claude", "chatgpt", "openai", "anthropic", "gpt", "gemini",
    "api", "cpu", "gpu", "json", "yaml", "toml", "http", "https", "url", "uri", "sdk", "usb", "tcp",
    "udp", "i2c", "spi", "uart", "pwm", "adc", "dac", "pid", "imu", "gps", "ai", "ml", "ui", "ux",
    "cli", "ide", "os", "pc", "hdmi", "ssd", "ram", "rom", "vpn", "dns", "ssh", "ftp", "css", "html",
    "sql", "mysql", "redis", "flask", "vue", "react", "java", "kotlin", "swift", "rust", "golang",
    "js", "ts", "cpp", "csharp", "matlab", "simulink", "ros", "mavlink", "px4", "ardupilot", "stm32",
    "esp32", "arduino", "jetson", "ubuntu", "linux", "windows", "macos", "android", "ios", "electron",
    "webpack", "vite", "pytorch", "tensorflow", "opencv", "paddleocr", "onnx", "cuda", "npm", "pip",
    "conda", "venv", "oauth", "jwt", "rest", "grpc", "mqtt", "websocket", "cors", "cdn",
}

PHRASE_TERMS = {
    "visual studio", "visual studio code", "vs code", "docker desktop", "node.js",
    "openmv", "raspberry pi", "github desktop", "google chrome", "microsoft edge",
}


def _is_identifier(token: str) -> bool:
    if "_" in token:
        return True
    if CAMEL_RE.match(token):
        return True
    if SCREAM_RE.match(token):
        return True
    if any(ch.isdigit() for ch in token):
        return True
    # PascalCase / proper-noun style (e.g. UIManager, OpenMV, PaddleOCR, GitHub)
    if sum(1 for ch in token if ch.isupper()) >= 2:
        return True
    return False


def should_translate(text: str, blocklist: Optional[Iterable[str]] = None) -> bool:
    s = (text or "").strip()
    if len(s) < 2:
        return False
    if CJK_RE.search(s):                 # contains Chinese -> already localized
        return False
    if not re.search(r"[A-Za-z]", s):
        return False
    if URL_RE.search(s) or DOMAIN_RE.search(s):
        return False
    if PATH_RE.search(s):
        return False
    if any(ch in CODE_HINT for ch in s):
        return False
    low = s.lower()
    if low in PHRASE_TERMS:
        return False
    if blocklist:
        for word in blocklist:
            word = (word or "").strip().lower()
            if word and word in low:
                return False
    tokens = s.split()
    if len(tokens) == 1:
        token = tokens[0]
        if _is_identifier(token):
            return False
        if token.lower() in TECH_TERMS:
            return False
        if not ALPHA_TOKEN_RE.match(token):
            return False
    else:
        meaningful = 0
        for tok in tokens:
            core = tok.strip(".,:!?;\"'()[]")
            if not core:
                continue
            if _is_identifier(core) or core.lower() in TECH_TERMS:
                continue
            if re.search(r"[A-Za-z]", core):
                meaningful += 1
        if meaningful == 0:
            return False
    letters = sum(ch.isalpha() for ch in s)
    return letters >= 2


def load_blocklist(path: Optional[str] = None) -> List[str]:
    if path is None:
        path = os.path.join(os.path.dirname(__file__), "blocklist.txt")
    terms: List[str] = []
    try:
        with open(path, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line and not line.startswith("#"):
                    terms.append(line)
    except OSError:
        pass
    return terms
