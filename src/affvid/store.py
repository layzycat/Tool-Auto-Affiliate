"""Kho dữ liệu SQLite: video chờ duyệt/đã đăng, chi phí, số liệu, cờ cảnh báo."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

Status = Literal["pending", "approved", "rejected", "posted", "redo", "posting"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, kol TEXT, product_name TEXT, affiliate_url TEXT,
  style TEXT, tts TEXT, lipsync TEXT, path TEXT, cost_vnd INTEGER, holding INTEGER,
  status TEXT NOT NULL DEFAULT 'pending', created_at TEXT, fb_post_id TEXT, error TEXT,
  notified INTEGER NOT NULL DEFAULT 0, posted_at TEXT);
CREATE TABLE IF NOT EXISTS costs (run_id TEXT, item TEXT, vnd INTEGER, at TEXT);
CREATE TABLE IF NOT EXISTS stats (video_id INTEGER, platform TEXT, date TEXT, views INTEGER, clicks INTEGER,
  orders INTEGER, commission_vnd INTEGER);
CREATE TABLE IF NOT EXISTS alerts (kind TEXT, month TEXT, PRIMARY KEY (kind, month));
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


class VideoRow(BaseModel):
    id: int
    run_id: str
    kol: str
    product_name: str
    affiliate_url: str
    style: str
    tts: str
    lipsync: str
    path: Path
    cost_vnd: int
    holding: bool
    status: Status
    created_at: str
    fb_post_id: str | None = None
    error: str | None = None


class Store:
    def __init__(self, db_path: Path):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self):
        from contextlib import closing, contextmanager

        @contextmanager
        def cm():
            with closing(sqlite3.connect(self.path, timeout=30)) as c:
                c.row_factory = sqlite3.Row
                with c:
                    yield c
        return cm()

    def _q(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._conn() as c:
            return c.execute(sql, args).fetchall()

    def _x(self, sql: str, args: tuple = ()) -> int:
        with self._conn() as c:
            return c.execute(sql, args).lastrowid

    @staticmethod
    def _row(r: sqlite3.Row) -> VideoRow:
        d = {k: r[k] for k in r.keys() if k not in ("notified", "posted_at")}
        d["holding"] = bool(d["holding"])
        return VideoRow(**d)

    # --- video
    def add_video(self, *, run_id, kol, product_name, affiliate_url, style, tts, lipsync, path, cost_vnd, holding,
                  status: Status = "pending") -> int:
        return self._x("INSERT INTO videos (run_id,kol,product_name,affiliate_url,style,tts,lipsync,path,cost_vnd,"
                       "holding,status,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                       (run_id, kol, product_name, affiliate_url, style, tts, lipsync, str(path), int(cost_vnd),
                        int(holding), status, datetime.now().isoformat(timespec="seconds")))

    def get(self, video_id: int) -> VideoRow | None:
        rows = self._q("SELECT * FROM videos WHERE id=?", (video_id,))
        return self._row(rows[0]) if rows else None

    def list(self, status: str | None = None) -> list[VideoRow]:
        if status:
            rows = self._q("SELECT * FROM videos WHERE status=? ORDER BY id", (status,))
        else:
            rows = self._q("SELECT * FROM videos ORDER BY id")
        return [self._row(r) for r in rows]

    def set_status(self, video_id: int, status: Status, *, fb_post_id: str | None = None,
                   error: str | None = None) -> None:
        posted_at = datetime.now().isoformat(timespec="seconds") if status == "posted" else None
        self._x("UPDATE videos SET status=?, fb_post_id=COALESCE(?, fb_post_id), error=?, "
                "posted_at=COALESCE(?, posted_at) WHERE id=?", (status, fb_post_id, error, posted_at, video_id))

    def claim_for_posting(self, video_id: int) -> bool:
        """Đánh dấu nguyên tử 'đang đăng'; False nếu video đang/đã được đăng."""
        with self._conn() as c:
            cur = c.execute("UPDATE videos SET status='posting' WHERE id=? AND status IN "
                            "('pending','approved','rejected','redo')", (video_id,))
            return cur.rowcount == 1

    def sibling_posted_on(self, video_id: int, day: str) -> bool:
        """Đã có biến thể khác cùng sản phẩm + KOL được đăng trong ngày?"""
        row = self.get(video_id)
        if row is None:
            return False
        return bool(self._q("SELECT 1 FROM videos WHERE id<>? AND kol=? AND product_name=? AND status='posted' "
                            "AND substr(posted_at,1,10)=?", (video_id, row.kol, row.product_name, day)))

    def posted_on(self, day: str) -> int:
        return int(self._q("SELECT COUNT(*) n FROM videos WHERE substr(posted_at,1,10)=?", (day,))[0]["n"])

    def unnotified(self) -> list[VideoRow]:
        return [self._row(r) for r in self._q("SELECT * FROM videos WHERE notified=0 AND status='pending' ORDER BY id")]

    def mark_notified(self, video_id: int) -> None:
        self._x("UPDATE videos SET notified=1 WHERE id=?", (video_id,))

    # --- chi phí
    def add_cost(self, run_id: str, item: str, vnd: int, at: str) -> None:
        self._x("INSERT INTO costs VALUES (?,?,?,?)", (run_id, item, int(vnd), at))

    def month_cost_vnd(self, month: str) -> int:
        return int(self._q("SELECT COALESCE(SUM(vnd),0) s FROM costs WHERE substr(at,1,7)=?", (month,))[0]["s"])

    # --- số liệu
    def add_stat(self, video_id: int, platform: str, date: str, *, views: int = 0, clicks: int = 0, orders: int = 0,
                 commission_vnd: int = 0) -> None:
        self._x("INSERT INTO stats VALUES (?,?,?,?,?,?,?)",
                (video_id, platform, date, int(views), int(clicks), int(orders), int(commission_vnd)))

    def stats_rows(self, date: str | None = None) -> list[sqlite3.Row]:
        sql = ("SELECT s.*, v.kol, v.style, v.product_name FROM stats s JOIN videos v ON v.id=s.video_id"
               + (" WHERE s.date=?" if date else ""))
        return self._q(sql, (date,) if date else ())

    def stats_summary(self) -> dict:
        keys = ("views", "clicks", "orders", "commission_vnd")
        out: dict = {"by_kol": {}, "by_style": {}, "by_platform": {}}
        for r in self.stats_rows():
            for group, k in (("by_kol", r["kol"]), ("by_style", r["style"]), ("by_platform", r["platform"])):
                g = out[group].setdefault(k, dict.fromkeys(keys, 0))
                for key in keys:
                    g[key] += r[key]
        return out

    # --- cảnh báo + meta
    def alert_sent(self, kind: str, month: str) -> bool:
        return bool(self._q("SELECT 1 FROM alerts WHERE kind=? AND month=?", (kind, month)))

    def mark_alert(self, kind: str, month: str) -> None:
        self._x("INSERT OR IGNORE INTO alerts VALUES (?,?)", (kind, month))

    def get_meta(self, key: str) -> str | None:
        rows = self._q("SELECT value FROM meta WHERE key=?", (key,))
        return rows[0]["value"] if rows else None

    def set_meta(self, key: str, value: str) -> None:
        self._x("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, value))
