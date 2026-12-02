# -*- coding: utf-8 -*-
"""
待办事项系统 - 后端服务
只用 Python 标准库，无需安装任何第三方软件
运行：python server.py
然后浏览器打开：http://localhost:8000
"""

import json
import os
import sqlite3
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

# 数据库文件路径（跟本脚本在同一个文件夹）
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "todos.db")


# ---------- 数据库相关 ----------
def init_db():
    """第一次运行时创建数据表"""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS todos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task TEXT NOT NULL,
            done INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # 如果表是空的，插入两条示例数据
    count = conn.execute("SELECT COUNT(*) FROM todos").fetchone()[0]
    if count == 0:
        conn.execute("INSERT INTO todos (task) VALUES (?)", ("点「+ 添加」新建一条待办",))
        conn.execute("INSERT INTO todos (task) VALUES (?)", ("勾选左边圆圈标记完成",))
    conn.commit()
    conn.close()


def db_query(sql, params=()):
    """执行查询，返回所有行"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # 让结果能按列名取值
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def db_execute(sql, params=()):
    """执行增删改"""
    conn = sqlite3.connect(DB_PATH)
    conn.execute(sql, params)
    conn.commit()
    conn.close()


# ---------- HTTP 服务 ----------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # 隐藏默认的访问日志，保持控制台干净

    def _send(self, status, data, content_type="application/json; charset=utf-8"):
        """统一发送响应"""
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        """读取请求体里的 JSON"""
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/" or path == "/index.html":
            # 返回前端页面
            html_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")
            with open(html_path, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        elif path == "/api/todos":
            # 查询所有待办
            rows = db_query("SELECT id, task, done, created_at FROM todos ORDER BY id DESC")
            self._send(200, rows)
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/todos":
            data = self._read_json()
            task = data.get("task", "").strip()
            if not task:
                self._send(400, {"error": "任务内容不能为空"})
                return
            db_execute("INSERT INTO todos (task) VALUES (?)", (task,))
            self._send(201, {"ok": True})
        else:
            self._send(404, {"error": "not found"})

    def do_PUT(self):
        path = urlparse(self.path).path
        if path.startswith("/api/todos/"):
            todo_id = path.split("/")[-1]
            data = self._read_json()
            done = 1 if data.get("done") else 0
            db_execute("UPDATE todos SET done=? WHERE id=?", (done, todo_id))
            self._send(200, {"ok": True})
        else:
            self._send(404, {"error": "not found"})

    def do_DELETE(self):
        path = urlparse(self.path).path
        if path.startswith("/api/todos/"):
            todo_id = path.split("/")[-1]
            db_execute("DELETE FROM todos WHERE id=?", (todo_id,))
            self._send(200, {"ok": True})
        else:
            self._send(404, {"error": "not found"})


if __name__ == "__main__":
    init_db()
    port = 8000
    print("=" * 50)
    print("  待办事项系统已启动")
    print("  请在浏览器打开：http://localhost:%d" % port)
    print("  按 Ctrl+C 停止服务")
    print("=" * 50)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止")
        server.shutdown()
