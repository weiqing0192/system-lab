# -*- coding: utf-8 -*-
"""
设备报修系统 - 后端服务
只使用 Python 标准库，无需安装第三方依赖
运行：python server.py
然后浏览器打开：http://localhost:8001
"""

import json
import os
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "repairs.db")
ALLOWED_DEPTS = ("资讯处", "行政部", "财务部", "人事室")


# ---------- 数据库相关 ----------
def init_db():
    """首次运行时创建报修数据表。"""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS repairs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reporter TEXT NOT NULL,
                dept TEXT NOT NULL,
                issue TEXT NOT NULL,
                done INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()


def db_query(sql, params=()):
    """执行查询并以字典列表返回所有行。"""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def db_execute(sql, params=()):
    """执行增删改，返回受影响行数和最后插入的行 ID。"""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        cursor = conn.execute(sql, params)
        conn.commit()
        return cursor.rowcount, cursor.lastrowid


# ---------- HTTP 服务 ----------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # 隐藏默认访问日志，保持控制台简洁

    def _send(self, status, data):
        """统一发送 JSON 响应。"""
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        """读取并校验 JSON 请求体。"""
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError as exc:
            raise ValueError("无效的 Content-Length") from exc
        if length <= 0:
            return {}
        if length > 1024 * 1024:
            raise ValueError("请求体过大")
        data = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return data

    @staticmethod
    def _repair_id(path):
        """从 /api/repairs/<id> 中提取正整数 ID。"""
        parts = path.strip("/").split("/")
        if len(parts) != 3 or parts[:2] != ["api", "repairs"]:
            return None
        try:
            repair_id = int(parts[2])
        except ValueError:
            return None
        return repair_id if repair_id > 0 else None

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            with open(os.path.join(BASE_DIR, "index.html"), "rb") as file:
                content = file.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return

        if path == "/api/repairs":
            rows = db_query("""
                SELECT id, reporter, dept, issue, done, created_at
                FROM repairs
                ORDER BY id DESC
            """)
            self._send(200, rows)
            return

        self._send(404, {"error": "接口不存在"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path != "/api/repairs":
            self._send(404, {"error": "接口不存在"})
            return

        try:
            data = self._read_json()
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            self._send(400, {"error": "请求体必须是有效的 JSON"})
            return

        reporter = data.get("reporter", "")
        dept = data.get("dept", "")
        issue = data.get("issue", "")
        if not all(isinstance(value, str) for value in (reporter, dept, issue)):
            self._send(400, {"error": "报修人、部门和问题描述必须是文本"})
            return

        reporter = reporter.strip()
        dept = dept.strip()
        issue = issue.strip()
        if not reporter or not dept or not issue:
            self._send(400, {"error": "报修人、部门和问题描述不能为空"})
            return
        if dept not in ALLOWED_DEPTS:
            self._send(400, {"error": "部门必须是资讯处、行政部、财务部或人事室"})
            return
        if len(reporter) > 50 or len(issue) > 500:
            self._send(400, {"error": "报修人最多 50 字，问题描述最多 500 字"})
            return

        _, repair_id = db_execute(
            "INSERT INTO repairs (reporter, dept, issue) VALUES (?, ?, ?)",
            (reporter, dept, issue),
        )
        self._send(201, {"ok": True, "id": repair_id})

    def do_PUT(self):
        path = urlparse(self.path).path
        repair_id = self._repair_id(path)
        if repair_id is None:
            self._send(404, {"error": "接口不存在"})
            return

        try:
            data = self._read_json()
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            self._send(400, {"error": "请求体必须是有效的 JSON"})
            return

        done = data.get("done")
        if not isinstance(done, bool):
            self._send(400, {"error": "done 必须是布尔值"})
            return

        affected_rows, _ = db_execute(
            "UPDATE repairs SET done = ? WHERE id = ?",
            (int(done), repair_id),
        )
        if affected_rows == 0:
            self._send(404, {"error": "报修记录不存在"})
            return
        self._send(200, {"ok": True, "id": repair_id, "done": done})

    def do_DELETE(self):
        path = urlparse(self.path).path
        repair_id = self._repair_id(path)
        if repair_id is None:
            self._send(404, {"error": "接口不存在"})
            return

        affected_rows, _ = db_execute("DELETE FROM repairs WHERE id = ?", (repair_id,))
        if affected_rows == 0:
            self._send(404, {"error": "报修记录不存在"})
            return
        self._send(200, {"ok": True, "id": repair_id})


if __name__ == "__main__":
    init_db()
    port = 8001
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("=" * 50)
    print("  设备报修系统已启动")
    print("  请在浏览器打开：http://localhost:%d" % port)
    print("  按 Ctrl+C 停止服务")
    print("=" * 50)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止")
    finally:
        server.server_close()
