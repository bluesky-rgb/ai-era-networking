# 第 37 讲：HTTP 演进与实时通信

**实践目标：手敲一个 HTTP/1.1 请求看清它的文本格式；用 curl 看到 HTTP/2 是怎么在 TLS 握手里「商量」出来的；再从零写一对 WebSocket 服务器和客户端，亲手完成升级握手、收发帧和服务器主动推送。**

**核心问题：HTTP 本来是「一问一答」的，聊天、大模型流式输出、实时行情这些需要「服务器主动说话」的场景是怎么实现的？** 有三条路：让响应一直不结束（SSE）、把连接升级成双向通道（WebSocket）、在 HTTP/2 的多路流上做双向流式调用（gRPC）。

### 使用场景

| 方式 | 方向 | 典型场景 |
| --- | --- | --- |
| 普通 HTTP 请求 | 客户端问、服务器答 | 网页、REST API |
| 轮询 / 长轮询 | 客户端不停地问；长轮询是服务器有事才答 | 老式聊天、兼容性要求高的场景 |
| SSE（Server-Sent Events） | 服务器 → 客户端，单向 | 大模型流式输出（第 13 讲）、通知、日志流 |
| WebSocket | 双向，任何一方随时可发 | 聊天、协同编辑、游戏、实时行情 |
| gRPC | 基于 HTTP/2，支持单次调用和三种流式调用 | 微服务之间、推理服务内部 |
| WebTransport | 基于 HTTP/3，双向，可不可靠传输 | 浏览器里的低延迟应用、云游戏 |

### 交互流程

**HTTP 四个版本的演进**：

| 版本 | 怎么传 | 解决了什么 | 留下的问题 |
| --- | --- | --- | --- |
| HTTP/1.0 | 一次请求一条 TCP 连接 | — | 每次都要握手 |
| HTTP/1.1 | 长连接；必须带 Host 头（一个 IP 多个网站）；分块传输 | 连接复用 | 一条连接同一时间只能处理一个请求，浏览器只好开 6 条并行 |
| HTTP/2 | 二进制帧，一条连接里多个流并行；HPACK 压缩头部 | 应用层的队头阻塞 | TCP 层的队头阻塞还在（第 36 讲） |
| HTTP/3 | 把 HTTP/2 的语义搬到 QUIC 上 | TCP 层队头阻塞、建连慢、换网断连 | UDP 可能被屏蔽 |

**HTTP/2 是怎么商量出来的**：在 TLS 的 ClientHello 里用 ALPN 列出「h2, http/1.1」，服务器在 ServerHello 里选一个，整个过程不额外花往返。

**WebSocket 的升级流程**：

1. 客户端发一个普通的 HTTP GET，带上 `Upgrade: websocket`、`Connection: Upgrade` 和一个随机生成的 `Sec-WebSocket-Key`
2. 服务器把这个 key 拼上协议规定的固定字符串，算 SHA-1 再转 Base64，放在 `Sec-WebSocket-Accept` 里，回复 `101 Switching Protocols`。这一步证明服务器真的懂 WebSocket，而不是一个普通网站的缓存
3. 从此这条 TCP 连接不再说 HTTP，而是双方互发**帧**：每帧开头 2 字节说明类型（文本、二进制、ping、pong、关闭）和长度；客户端发出的帧必须用随机 4 字节做掩码，防止中间的代理缓存被「投毒」
4. 任何一方都可以随时发帧；结束时发关闭帧

**SSE 的格式**更简单：服务器返回 `Content-Type: text/event-stream`，然后不断写 `data: 内容` 加一个空行。浏览器的 EventSource 断线后会自动重连。

### 关键机制

- **为什么大模型 API 多用 SSE 而不是 WebSocket**：只需要服务器单向流式输出；它就是普通 HTTP，能直接穿过各种代理、负载均衡和 CDN，认证和限流也和普通 API 一样
- **WebSocket 的代价**：长连接会占着服务器和负载均衡的资源；中间设备可能因为长时间没有数据而断开连接，所以要定期发 ping
- **gRPC 的四种调用**：一问一答、服务器流（一问多答）、客户端流（多问一答）、双向流；用 Protocol Buffers 定义接口和编码数据

### 动手实践

**第一步：手敲 HTTP/1.1**。HTTP/1.1 就是纯文本，用 nc 就能发：

```bash
printf 'GET / HTTP/1.1\r\nHost: example.com\r\nConnection: close\r\n\r\n' | nc example.com 80 | head -20
```

**第二步：看 HTTP/2 的协商**：

```bash
curl -sv --http2 -o /dev/null https://www.example.com 2>&1 | grep -iE "ALPN|HTTP/2|using"
```

**第三步：从零写 WebSocket 服务器**。存为 `ws_server.py`：

```python
# 手写 WebSocket 服务器：先用 HTTP「升级」握手，然后在同一条 TCP 连接上双向收发「帧」
# 用法：python3 ws_server.py   （监听 8765，把收到的每条消息加上前缀发回去，并每秒主动推送一次时间）
import asyncio, base64, hashlib, struct, time

MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"       # 协议规定的固定字符串（RFC 6455）

def frame(text):                                     # 服务器发出的帧不需要掩码
    data = text.encode()
    head = bytes([0x81])                             # FIN=1，opcode=1（文本）
    head += bytes([len(data)]) if len(data) < 126 else bytes([126]) + struct.pack("!H", len(data))
    return head + data

async def read_frame(r):
    b1, b2 = await r.readexactly(2)
    opcode, length = b1 & 0x0F, b2 & 0x7F
    if length == 126:
        length = struct.unpack("!H", await r.readexactly(2))[0]
    mask = await r.readexactly(4)                    # 浏览器/客户端发来的帧必须带 4 字节掩码
    payload = bytes(b ^ mask[i % 4] for i, b in enumerate(await r.readexactly(length)))
    return opcode, payload.decode(errors="replace")

async def handle(r, w):
    request = (await r.readuntil(b"\r\n\r\n")).decode()
    key = next(l.split(":", 1)[1].strip() for l in request.split("\r\n") if l.lower().startswith("sec-websocket-key"))
    accept = base64.b64encode(hashlib.sha1((key + MAGIC).encode()).digest()).decode()
    w.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
             f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
    print(f"握手完成：客户端 key={key}，回复 accept={accept}")

    async def push():                                # 服务器主动推送：这是 HTTP 请求/响应模式做不到的
        while True:
            await asyncio.sleep(1)
            w.write(frame(f"[推送] 服务器时间 {time.strftime('%H:%M:%S')}"))
    pusher = asyncio.create_task(push())
    try:
        while True:
            opcode, text = await read_frame(r)
            if opcode == 8:                          # 8 = 关闭帧
                break
            print("收到：", text)
            w.write(frame(f"服务器回声：{text}"))
    except asyncio.IncompleteReadError:
        pass
    pusher.cancel(); w.close()

async def main():
    await asyncio.start_server(handle, "0.0.0.0", 8765)
    print("WebSocket 服务器监听 8765")
    await asyncio.Event().wait()

asyncio.run(main())
```

**第四步：从零写 WebSocket 客户端**。存为 `ws_client.py`：

```python
# 手写 WebSocket 客户端：发 HTTP 升级请求，校验服务器的 accept 值，然后收发几条消息
import asyncio, base64, hashlib, os, struct

MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

def frame(text, opcode=1):
    data, mask = text.encode(), os.urandom(4)
    head = bytes([0x80 | opcode, 0x80 | len(data)])  # 第二字节最高位=1 表示带掩码（这里只处理短消息）
    return head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data))

async def main():
    r, w = await asyncio.open_connection("127.0.0.1", 8765)
    key = base64.b64encode(os.urandom(16)).decode()
    w.write(("GET /chat HTTP/1.1\r\nHost: 127.0.0.1:8765\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
             f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
    resp = (await r.readuntil(b"\r\n\r\n")).decode()
    expect = base64.b64encode(hashlib.sha1((key + MAGIC).encode()).digest()).decode()
    print(resp.split("\r\n")[0], "| accept 校验", "通过" if expect in resp else "失败")
    for msg in ["你好", "这是第二条"]:
        w.write(frame(msg))
    for _ in range(4):                               # 读 2 条回声 + 至少 2 条主动推送
        b1, b2 = await r.readexactly(2)
        n = b2 & 0x7F
        if n == 126:
            n = struct.unpack("!H", await r.readexactly(2))[0]
        print("收到：", (await r.readexactly(n)).decode())
    w.write(frame("", opcode=8))                     # 发关闭帧
    w.close()

asyncio.run(main())
```

我在本机跑过：客户端收到「HTTP/1.1 101 Switching Protocols」且 accept 校验通过，先收到两条回声，接着收到服务器每秒主动推送的时间。也可以在浏览器开发者工具的控制台里运行 `ws = new WebSocket("ws://127.0.0.1:8765"); ws.onmessage = e => console.log(e.data); ws.send("来自浏览器")`，用真正的浏览器连你的服务器。

**第五步：SSE 对照**。运行第 13 讲的 `mock_llm.py`，用 `curl -N http://127.0.0.1:8000` 直接看到 `data:` 一行一行到达。

**完成标准**

- [ ] 手敲的 HTTP 请求拿到了 200，并说明去掉 Host 头会怎样
- [ ] 在 curl 输出里找到 ALPN 协商结果
- [ ] 用 Wireshark 抓一次 WebSocket（过滤条件 `websocket`），找到升级请求、101 响应和带掩码的客户端帧
- [ ] 浏览器控制台连上你自己的 WebSocket 服务器并收到推送

### 自测题

1. HTTP/2 已经能在一条连接里并行多个请求，为什么还要 HTTP/3？
2. 一个聊天应用要同时支持 10 万个在线用户，用 WebSocket 会面临什么网络层面的压力？
3. 为什么 WebSocket 客户端的帧要加掩码，而服务器的不用？

**参考答案**

1. HTTP/2 的多个流仍在一条 TCP 里，丢一个包所有流都等（TCP 层的队头阻塞），建连和换网的问题也还在。
2. 10 万条长连接要占用服务器内存和文件描述符、负载均衡和 NAT 的连接表项；还要定期发心跳防止被中间设备断开，重启服务器时要有序迁移连接。
3. 防止恶意网页通过 WebSocket 发出一串「看起来像 HTTP 请求」的字节，骗过不懂 WebSocket 的中间代理、污染它的缓存。

---

[← 第 36 讲](lecture-36.md) · [第八部分：协议原理深入](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l37/) · [第 38 讲 →](lecture-38.md)
