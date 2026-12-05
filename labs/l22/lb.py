# 极简四层（TCP）负载均衡器：轮询分发 + 健康检查
# 用法：python3 lb.py 后端1:端口 后端2:端口 ...
import asyncio, itertools, sys

BACKENDS = [(h, int(p)) for h, p in (a.split(":") for a in sys.argv[1:])] or \
           [("127.0.0.1", 9001), ("127.0.0.1", 9002), ("127.0.0.1", 9003)]
healthy = set(BACKENDS)
rr = itertools.cycle(BACKENDS)

async def health_check():
    while True:                                   # 每 2 秒试连一次每个后端
        for b in BACKENDS:
            try:
                _, w = await asyncio.wait_for(asyncio.open_connection(*b), 1)
                w.close()
                if b not in healthy:
                    print(f"后端 {b[0]}:{b[1]} 恢复")
                healthy.add(b)
            except (OSError, asyncio.TimeoutError):
                if b in healthy:
                    print(f"后端 {b[0]}:{b[1]} 不健康，暂停分发")
                healthy.discard(b)
        await asyncio.sleep(2)

async def pipe(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    finally:
        writer.close()

async def handle(reader, writer):
    for _ in range(len(BACKENDS)):                # 轮询，跳过不健康的
        b = next(rr)
        if b in healthy:
            break
    else:
        writer.close()
        return
    r2, w2 = await asyncio.open_connection(*b)
    await asyncio.gather(pipe(reader, w2), pipe(r2, writer))

async def main():
    asyncio.create_task(health_check())
    await asyncio.start_server(handle, "0.0.0.0", 8000)
    print(f"负载均衡器监听 8000，后端：{BACKENDS}")
    await asyncio.Event().wait()

asyncio.run(main())
