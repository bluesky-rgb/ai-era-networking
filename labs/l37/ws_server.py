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
