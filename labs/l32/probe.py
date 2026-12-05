# 黑盒监控探针：定期探测一组目标，统计可用率和延迟分位数，超阈值就告警，并把原始数据写进 CSV
# 原理和 Prometheus blackbox_exporter、各种拨测服务相同
# 用法：python3 probe.py [轮数] [间隔秒数]
import asyncio, csv, sys, time, urllib.request

TARGETS = [                                    # 名字、类型、地址；按你的实验环境修改
    ("本机网站", "http", "http://127.0.0.1:8080/"),
    ("本机 SSH", "tcp", "127.0.0.1:22"),
]
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 20
INTERVAL = float(sys.argv[2]) if len(sys.argv) > 2 else 0.5
P95_LIMIT_MS, LOSS_LIMIT = 200, 0.05           # 告警阈值

async def check(kind, addr):
    t = time.perf_counter()
    try:
        if kind == "tcp":
            host, port = addr.rsplit(":", 1)
            _, w = await asyncio.wait_for(asyncio.open_connection(host, int(port)), 2)
            w.close()
        else:                                   # http：要求返回 2xx/3xx
            await asyncio.wait_for(asyncio.to_thread(urllib.request.urlopen, addr, timeout=2), 3)
        return (time.perf_counter() - t) * 1000
    except Exception:
        return None                             # 失败记为一次丢失

def pct(values, p):
    v = sorted(values)
    return v[min(len(v) - 1, int(len(v) * p))] if v else float("nan")

async def main():
    samples = {name: [] for name, _, _ in TARGETS}
    with open("probe.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["时间", "目标", "延迟毫秒"])
        for _ in range(ROUNDS):
            results = await asyncio.gather(*(check(k, a) for _, k, a in TARGETS))
            for (name, _, _), ms in zip(TARGETS, results):
                samples[name].append(ms)
                out.writerow([time.strftime("%H:%M:%S"), name, "" if ms is None else f"{ms:.2f}"])
            await asyncio.sleep(INTERVAL)
    print(f"{'目标':10} {'可用率':>6} {'p50':>8} {'p95':>8} {'p99':>8}  状态")
    for name, vals in samples.items():
        ok = [v for v in vals if v is not None]
        loss = 1 - len(ok) / len(vals)
        p50, p95, p99 = pct(ok, .5), pct(ok, .95), pct(ok, .99)
        alarm = "告警" if loss > LOSS_LIMIT or not ok or p95 > P95_LIMIT_MS else "正常"
        print(f"{name:10} {1 - loss:6.0%} {p50:7.1f}ms {p95:7.1f}ms {p99:7.1f}ms  {alarm}")
    print("原始数据已写入 probe.csv")

asyncio.run(main())
