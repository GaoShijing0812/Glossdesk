"""Optional persistence with graceful local fallback.

- HistoryStore: RDS for MySQL if configured (env GLOSSDESK_RDS_*), else local SQLite.
- CacheStore:   DCS for Redis if configured (env GLOSSDESK_REDIS_*), else in-process dict.

This lets the same code run locally with zero setup and, in the cloud, use real
Huawei Cloud RDS / Redis just by setting environment variables.
"""
from __future__ import annotations

import os
import sqlite3
import threading
import time
from typing import List, Optional


class HistoryStore:
    def __init__(self):
        self.mode = "sqlite"
        self._lock = threading.Lock()
        self._mysql = None
        self._sqlite = None
        host = os.environ.get("GLOSSDESK_RDS_HOST", "").strip()
        if host:
            try:
                import pymysql  # type: ignore

                self._mysql = pymysql.connect(
                    host=host,
                    port=int(os.environ.get("GLOSSDESK_RDS_PORT", "3306")),
                    user=os.environ.get("GLOSSDESK_RDS_USER", "root"),
                    password=os.environ.get("GLOSSDESK_RDS_PASSWORD", ""),
                    database=os.environ.get("GLOSSDESK_RDS_DATABASE", "glossdesk"),
                    charset="utf8mb4",
                    autocommit=True,
                )
                self._execute(
                    "CREATE TABLE IF NOT EXISTS history ("
                    "id INT AUTO_INCREMENT PRIMARY KEY, ts VARCHAR(32), backend VARCHAR(16), "
                    "src TEXT, dst TEXT, translated TINYINT)"
                )
                self.mode = "rds"
                return
            except Exception:
                self._mysql = None
                self.mode = "sqlite"
        path = os.environ.get("GLOSSDESK_SQLITE", "glossdesk_history.db")
        self._sqlite = sqlite3.connect(path, check_same_thread=False)
        self._sqlite.execute(
            "CREATE TABLE IF NOT EXISTS history ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, backend TEXT, "
            "src TEXT, dst TEXT, translated INTEGER)"
        )
        self._sqlite.commit()

    def _execute(self, sql, params=None):
        with self._lock:
            cursor = self._mysql.cursor()
            cursor.execute(sql, params or ())
            cursor.close()

    def record(self, backend: str, blocks: List[dict]) -> None:
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        rows = [(ts, backend, b.get("src", ""), b.get("dst", ""), 1 if b.get("translated") else 0)
                for b in blocks]
        if not rows:
            return
        try:
            if self.mode == "rds" and self._mysql is not None:
                with self._lock:
                    cursor = self._mysql.cursor()
                    cursor.executemany(
                        "INSERT INTO history (ts, backend, src, dst, translated) VALUES (%s,%s,%s,%s,%s)",
                        rows,
                    )
                    cursor.close()
            elif self._sqlite is not None:
                with self._lock:
                    self._sqlite.executemany(
                        "INSERT INTO history (ts, backend, src, dst, translated) VALUES (?,?,?,?,?)",
                        rows,
                    )
                    self._sqlite.commit()
        except Exception:
            pass

    def recent(self, limit: int = 50) -> List[dict]:
        rows = []
        try:
            if self.mode == "rds" and self._mysql is not None:
                with self._lock:
                    cursor = self._mysql.cursor()
                    cursor.execute(
                        "SELECT ts, backend, src, dst, translated FROM history ORDER BY id DESC LIMIT %s",
                        (limit,),
                    )
                    rows = cursor.fetchall()
                    cursor.close()
            elif self._sqlite is not None:
                with self._lock:
                    cursor = self._sqlite.execute(
                        "SELECT ts, backend, src, dst, translated FROM history ORDER BY id DESC LIMIT ?",
                        (limit,),
                    )
                    rows = cursor.fetchall()
        except Exception:
            return []
        return [{"ts": r[0], "backend": r[1], "src": r[2], "dst": r[3], "translated": bool(r[4])}
                for r in rows]


class CacheStore:
    def __init__(self):
        self.mode = "memory"
        self._lock = threading.Lock()
        self._redis = None
        self._dict = {}
        host = os.environ.get("GLOSSDESK_REDIS_HOST", "").strip()
        if host:
            try:
                import redis  # type: ignore

                self._redis = redis.Redis(
                    host=host,
                    port=int(os.environ.get("GLOSSDESK_REDIS_PORT", "6379")),
                    db=int(os.environ.get("GLOSSDESK_REDIS_DB", "0")),
                    password=os.environ.get("GLOSSDESK_REDIS_PASSWORD") or None,
                    decode_responses=True,
                    socket_timeout=3,
                )
                self._redis.ping()
                self.mode = "redis"
                return
            except Exception:
                self._redis = None
                self.mode = "memory"

    @staticmethod
    def _key(backend: str, text: str) -> str:
        return f"glossdesk:{backend}:en:zh:{text}"

    def get(self, backend: str, text: str) -> Optional[str]:
        key = self._key(backend, text)
        try:
            if self.mode == "redis" and self._redis is not None:
                return self._redis.get(key)
            with self._lock:
                return self._dict.get(key)
        except Exception:
            return None

    def set(self, backend: str, text: str, value: str) -> None:
        key = self._key(backend, text)
        try:
            if self.mode == "redis" and self._redis is not None:
                self._redis.setex(key, 86400, value)
            else:
                with self._lock:
                    self._dict[key] = value
        except Exception:
            pass
