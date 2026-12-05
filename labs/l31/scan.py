# 并发 TCP 端口扫描 + 抓取服务「横幅」，原理和 nmap 的 -sT（完整连接扫描）相同
# 只扫描你自己拥有或明确获得授权的机器！
# 用法：python3 scan.py <目标> [起始端口-结束端口]
import asyncio, sys, time

host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
lo, hi = map(int, (sys.argv[2] if len(sys.argv) > 2 else "1-1024").split("-"))
limit = asyncio.Semaphore(500)                 # 同时最多 500 个连接，太多会被当成攻击或耗尽资源

async def probe(port):
    async with limit:
        try:
            r, w = await asyncio.wait_for(asyncio.open_connection(host, port), 1)
        except asyncio.TimeoutError:
            return port, "filtered", ""         # 没有任何回应：多半被防火墙静默丢弃
        except ConnectionRefusedError:
            return port, "closed", ""           # 对方回了 RST：主机在，但端口没开
        except OSError:
            return port, "filtered", ""
        banner = ""
        try:                                    # 有的服务一连上就自报家门（SSH、SMTP）；HTTP 要先问一句
            w.write(b"HEAD / HTTP/1.0\r\n\r\n")
            await w.drain()
            banner = (await asyncio.wait_for(r.read(200), 1)).decode(errors="replace").splitlines()[0]
        except Exception:
            pass
        w.close()
        return port, "open", banner

async def main():
    t = time.perf_counter()
    results = await asyncio.gather(*(probe(p) for p in range(lo, hi + 1)))
    counts = {"open": 0, "closed": 0, "filtered": 0}
    for port, state, banner in results:
        counts[state] += 1
        if state == "open":
            print(f"{port:>5}/tcp  open  {banner}")
    print(f"扫描 {host} 的 {hi - lo + 1} 个端口用时 {time.perf_counter() - t:.1f} 秒：{counts}")

asyncio.run(main())
