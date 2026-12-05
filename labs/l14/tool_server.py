# 极简「工具服务器」：用 JSON-RPC over HTTP POST 提供两个方法，风格类似 MCP，但不是完整的 MCP 实现
import json, socket, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NODELAY = "--nodelay" in sys.argv   # 加上这个参数就关闭 Nagle 算法
TOOLS = [{"name": "add", "description": "两个数相加"}]

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"   # 支持长连接（keep-alive）

    def setup(self):
        super().setup()
        if NODELAY:
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if req["method"] == "tools/list":
            result = {"tools": TOOLS}
        elif req["method"] == "tools/call":
            a, b = req["params"]["arguments"]["a"], req["params"]["arguments"]["b"]
            result = {"content": [{"type": "text", "text": str(a + b)}]}
        else:
            result = None
        body = json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": result}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

print(f"工具服务器已启动：端口 8001，TCP_NODELAY={NODELAY}")
ThreadingHTTPServer(("0.0.0.0", 8001), Handler).serve_forever()
