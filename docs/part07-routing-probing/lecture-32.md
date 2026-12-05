# 第 32 讲：网络探测（三）——测量与监控

**实践目标：写一个「拨测探针」，持续探测实验网络里的服务，统计可用率和 p50/p95/p99 延迟；人为制造故障，看它按时告警；再用被动的计数器和 iperf3 补上流量、连接数和吞吐。**

**核心问题：怎么在用户投诉之前就知道网络出了问题？「平均延迟 20 毫秒」为什么可能仍有很多用户觉得卡？** 靠主动拨测和被动采集双管齐下；并且要看分位数，平均值会把少数很慢的请求「平均掉」。

### 核心概念

| 方式 | 怎么做 | 能发现什么 | 例子 |
| --- | --- | --- | --- |
| 主动探测（拨测） | 模拟用户定时去访问 | 「用户看到的」可用性和延迟 | ping、HTTP 检查、blackbox\_exporter、各种拨测服务 |
| 设备计数器 | 读网卡、交换机的字节数、丢包数、错误数 | 哪个口满了、哪个口在出错 | `ip -s link`、SNMP、流式遥测（gNMI） |
| 流量记录 | 统计「谁和谁通信、传了多少」 | 流量构成、异常流量 | NetFlow、sFlow、IPFIX、conntrack |
| 抓包 | 记录完整的包 | 最细的细节，但数据量大 | tcpdump、Wireshark |

**分位数**：p99 = 100 次请求里第 99 慢的那次。如果 100 次里 98 次 10 毫秒、2 次 1 秒，平均是 29.8 毫秒，看起来不错，但 p99 是 1 秒——一个页面要发 50 个请求时，几乎每个用户都会碰到那 1 秒。

**告警的两个原则**：按「用户感受」设阈值（可用率、p95）而不是按「CPU 高不高」；要连续几次超阈值再告，避免一点抖动就半夜叫醒人。

### 类比：体检与心电监护

主动探测像定期打电话问「你还好吗」；设备计数器像体温和心率；流量记录像通话记录；抓包像把每一通电话都录下来。平时看前三个，出了疑难杂症才用第四个。

### 和 AI 的关系

- 大模型推理服务的服务等级一般就是用首字延迟、每字间隔的 p95/p99 定义的（第 13 讲）
- 训练集群要持续监控每条链路的错误计数和拥塞标记，一条有问题的光模块就能拖慢整个作业（第 8 讲）

### 动手实践

**第一步：拨测探针**。存为 `probe.py`：

```python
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
```

我在本机跑过：正常的网站可用率 100%、状态正常；未开启的 SSH 端口可用率 0%、触发告警。

**第二步：在实验底座里探测**。把 TARGETS 改成：

```python
TARGETS = [
    ("vps 网站", "http", "http://203.0.113.100/"),
    ("vps 8000", "tcp", "203.0.113.100:8000"),
]
```

然后在 pc-a 上跑两次，一次正常，一次在 gw-a 上制造故障：

```bash
docker exec -d vps python3 -m http.server 80
docker exec -d vps python3 -m http.server 8000
docker cp probe.py pc-a:/
docker exec -w / pc-a python3 /probe.py 40 0.2                       # 正常情况

docker exec gw-a apk add -q iproute2-tc
docker exec gw-a tc qdisc add dev eth0 root netem delay 150ms 50ms loss 10%   # 延迟、抖动和丢包
docker exec -w / pc-a python3 /probe.py 40 0.2                       # 应触发告警
docker exec gw-a tc qdisc del dev eth0 root
docker cp pc-a:/probe.csv .                                         # 用表格软件打开，画延迟曲线
```

**第三步：被动采集和吞吐**：

```bash
docker exec gw-a ip -s link show eth0          # 网卡收发字节数、包数、丢弃数、错误数
docker exec gw-a conntrack -C                  # 当前有多少条连接经过这台路由器
docker exec gw-a conntrack -L                  # 谁和谁在通信：最简单的「流量记录」
docker exec -d vps iperf3 -s
docker exec pc-a iperf3 -c 203.0.113.100 -t 5  # 经过 NAT 的吞吐
```

**完成标准**

- [ ] 正常时两个目标都「正常」，制造故障后触发「告警」，并记录两次的 p50 和 p99
- [ ] 用 probe.csv 算出故障期间的平均延迟，和 p99 对比，说明为什么告警要用分位数
- [ ] 给 probe.py 加「连续 3 轮超阈值才告警」的逻辑
- [ ] 说出：主动拨测发现了问题之后，你会用第三步的哪个命令去定位问题在哪

### 自测题

1. 为什么拨测探针最好放在多个不同的地方（不同城市、不同运营商）？
2. 为什么流量记录（NetFlow/sFlow）通常是「抽样」的？
3. 一条链路利用率平均 40%，为什么仍然可能丢包？

**参考答案**

1. 只在一个地方探测，探针自己的网络出问题时会误报；多点探测还能区分「全局故障」和「某个地区、某个运营商的问题」。
2. 高速链路每秒有几百万个包，全量记录代价太大；抽样已足以看出流量构成和大流。
3. 平均值是按分钟算的，而突发流量（第 3 讲的 incast）在几毫秒内就能打满交换机缓存。

---

[← 第 31 讲](lecture-31.md) · [第七部分：路由进阶与网络探测](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l32/) · [第 33 讲 →](../extra-streaming/lecture-33.md)
