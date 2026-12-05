# 模拟一个 Agent 连续调用工具 N 次，对比「每次新建连接」和「复用一条连接」的总耗时
import http.client, json, sys, time
from urllib.parse import urlparse

url = urlparse(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8001")
N = 20

def call(conn, i):
    body = json.dumps({"jsonrpc": "2.0", "id": i, "method": "tools/call",
                       "params": {"name": "add", "arguments": {"a": i, "b": 1}}})
    conn.request("POST", "/mcp", body, {"Content-Type": "application/json"})
    return json.loads(conn.getresponse().read())

# 方式一：每次调用都新建 TCP 连接
start = time.perf_counter()
for i in range(N):
    conn = http.client.HTTPConnection(url.hostname, url.port)
    call(conn, i)
    conn.close()
fresh = time.perf_counter() - start

# 方式二：一条连接用到底
start = time.perf_counter()
conn = http.client.HTTPConnection(url.hostname, url.port)
for i in range(N):
    result = call(conn, i)
conn.close()
reuse = time.perf_counter() - start

print(f"最后一次调用的结果：{result['result']['content'][0]['text']}")
print(f"{N} 次调用，每次新建连接：{fresh * 1000:.0f} ms（平均每次 {fresh / N * 1000:.1f} ms）")
print(f"{N} 次调用，复用一条连接：{reuse * 1000:.0f} ms（平均每次 {reuse / N * 1000:.1f} ms）")
