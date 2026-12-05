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
