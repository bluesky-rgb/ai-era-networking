# 第 14 讲：API、Agent 与 MCP

**实践目标：写一个极简的「工具服务器」和一个模拟 Agent，测出连续调用 20 次工具时，「新建连接」和「复用连接」的差距，并亲手踩一次 TCP 的 40 毫秒陷阱。**

**核心问题：AI Agent 是怎么通过网络调用工具的？** 本质上是一连串 HTTP 请求：应用问模型、模型决定调哪个工具、应用去调工具、再把结果交回模型，循环往复。

### 核心概念

**Agent 循环**：

1. 应用把用户请求和可用工具列表发给模型 API
2. 模型返回「我要调用某工具，参数是……」
3. 应用去调该工具（本地程序或远程服务）
4. 把结果发回模型，回到第 2 步，直到模型给出最终答案

一个复杂任务可能循环几十次，每一步的网络延迟都会累加。

**MCP（Model Context Protocol）**：一个开放协议，规定 AI 应用怎么发现和调用外部的工具与数据。它用 JSON-RPC 编码消息，定义了两种标准传输：

| 传输方式 | 怎么通信 | 适用场景 |
| --- | --- | --- |
| stdio | 客户端启动工具子进程，通过标准输入输出收发消息，不走网络 | 本机工具 |
| Streamable HTTP | 每条消息是发到同一个地址的 HTTP POST，回复是一个 JSON 或一段流式响应（SSE） | 远程工具服务 |

MCP 规范在持续修订。2026 年 7 月 28 日的版本去掉了协议层面的会话，每个请求自己携带版本等信息，这让负载均衡器可以自由地把请求分到不同服务器。

### 类比：秘书打电话办事

老板（模型）不断吩咐秘书（应用）去问财务、查库存、订会议室（工具）。MCP 是统一的「办事格式」，任何部门只要按这个格式接电话就能被调用。如果每次都重新拨号、自我介绍，办十件事就要多花十倍的开场时间。

### 和 AI 的关系

- Agent 的总耗时 ≈ 步数 ×（模型耗时 + 工具耗时 + 网络往返），步数一多，网络细节就会被放大
- 工具服务应该部署在靠近调用方的地方，并复用连接
- 远程工具就是一个网络服务，第 4 讲的 TLS、身份验证、访问控制同样重要

### 动手实践

**第一步：工具服务器**。存为 `tool_server.py`。它用 JSON-RPC over HTTP POST，风格类似 MCP，但只是教学用的简化版。

```python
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
```

**第二步：模拟 Agent**。存为 `agent_client.py`。

```python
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
```

**第三步：在本机跑，先踩坑**。先运行 `python3 tool_server.py`，再在另一个终端运行 `python3 agent_client.py`。我在 Linux 上跑的结果出人意料：新建连接平均每次约 0.7 ms，**复用连接反而每次约 42 ms**。这就是著名的「Nagle 算法 + 延迟确认」陷阱：服务器分两次写出响应头和响应体，Nagle 要等第一段被确认后才发第二段，而对方的延迟确认会等约 40 ms。改用 `python3 tool_server.py --nodelay` 重新测，我这里复用连接降到了每次约 0.3 ms。

**第四步：加上真实的 RTT**。用第 3 讲的办法，让工具服务器跑在有 25 ms 延迟的容器里（在两个脚本所在目录执行）：

```bash
docker network create labnet   # 第 3 讲建过可跳过
docker run -d --name tools --network labnet --cap-add NET_ADMIN -v "$PWD":/lab -w /lab python:3-alpine \
  sh -c "apk add -q iproute2-tc && tc qdisc add dev eth0 root netem delay 25ms && python tool_server.py --nodelay"
docker run --rm --network labnet -v "$PWD":/lab -w /lab python:3-alpine python agent_client.py http://tools:8001
docker rm -f tools
```

| 场景 | 每次新建连接（平均） | 复用连接（平均） |
| --- | --- | --- |
| 本机，未关 Nagle |  |  |
| 本机，--nodelay |  |  |
| 25 ms 延迟，--nodelay |  |  |

**完成标准**

- [ ] 解释本机未关 Nagle 时为什么复用连接反而慢
- [ ] 在 25 ms 延迟下，用「每次调用花几个 RTT」解释两种方式的差距
- [ ] 用 Wireshark 抓一次本机回环的流量，找到 JSON-RPC 请求体里的 method 字段

### 自测题

1. 一个 Agent 任务调用 30 次远程工具，RTT 为 80 ms，用 HTTPS 且每次新建连接，仅建连就多花多少时间？
2. 本地工具为什么更适合用 stdio 传输？
3. 为什么去掉协议层会话，有利于把工具服务部署在负载均衡器后面？

**参考答案**

1. 每次多 TCP + TLS 约 2 个 RTT，即 160 ms；30 次就是约 4.8 秒。
2. 不经过网络协议栈，没有建连和加密开销，也不用暴露网络端口。
3. 每个请求自带所需信息，任何一台后端都能处理，负载均衡器不必把同一客户端固定到同一台服务器。

来源：[MCP 传输规范（2026-07-28）](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports)、[MCP 更新日志](https://modelcontextprotocol.io/specification/latest/changelog)

---

[← 第 13 讲](lecture-13.md) · [第四部分：推理与应用](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l14/) · [第 15 讲 →](../part05-complex-scenarios/lecture-15.md)
