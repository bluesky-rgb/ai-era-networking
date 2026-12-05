# 内网穿透 agent（放在内网机器上）：主动连出去，把中继转来的访问送到本地服务
# 用法：python3 agent.py <中继 IP> <本地服务端口>
import asyncio, sys

RELAY = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
LOCAL_PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 80

async def pipe(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    finally:
        writer.close()

async def serve_one(n):
    r1, w1 = await asyncio.open_connection(RELAY, 7000)            # 连出去：数据连接
    w1.write(f"DATA {n}\n".encode())
    r2, w2 = await asyncio.open_connection("127.0.0.1", LOCAL_PORT)  # 连本地服务
    await asyncio.gather(pipe(r1, w2), pipe(r2, w1))

async def main():
    reader, writer = await asyncio.open_connection(RELAY, 7000)    # 连出去：控制连接
    writer.write(b"CTRL\n")
    print(f"已连上中继 {RELAY}:7000，把访问转给本地端口 {LOCAL_PORT}")
    while line := await reader.readline():
        n = int(line.decode().split()[1])
        asyncio.create_task(serve_one(n))

asyncio.run(main())
