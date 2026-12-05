# 一个假的「大模型」流式服务：先模拟 prefill 思考，再一个字一个字吐出来
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PREFILL = 0.30   # 模拟处理输入的时间（秒），决定首字延迟
PER_TOKEN = 0.05 # 模拟每生成一个字的时间（秒）
ANSWER = "网络是AI集群的血管，带宽和延迟决定了算力能发挥多少。"

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.end_headers()
        time.sleep(PREFILL)
        for ch in ANSWER:
            self.wfile.write(f"data: {ch}\n\n".encode())
            self.wfile.flush()
            time.sleep(PER_TOKEN)
        self.wfile.write(b"data: [DONE]\n\n")

    def log_message(self, *args):
        pass

print("模拟服务已启动：http://127.0.0.1:8000")
ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
