# 第 27 讲：广域网与运营商网络——MPLS、SD-WAN、Anycast

**实践目标：在第 19 讲的双线环境上跑一个自己写的 SD-WAN 控制程序：它持续探测两条线的延迟和丢包，一条线变差就自动把业务切走；（可选）在第 20 讲的 FRR 环境里搭一个 Anycast 地址，看流量自动去最近的节点。**

**核心问题：企业的分公司、工厂、云上系统怎么连成一张可靠的网？为什么 1.1.1.1 这样的地址全世界都很快？** 前者靠专线、MPLS 和 SD-WAN，后者靠 Anycast：同一个地址在世界各地同时宣告，路由自动把你带到最近的那个。

### 核心概念

| 技术 | 是什么 | 优点 | 代价 |
| --- | --- | --- | --- |
| 专线 | 运营商给你一条独占带宽的电路 | 稳定、有服务等级保障 | 贵，开通慢 |
| MPLS VPN | 运营商网络里给包打「标签」，按标签转发；不同客户的路由用 VRF 隔离（第 29 讲） | 多点互联、可做流量工程 | 依赖一家运营商，贵 |
| SD-WAN | 在普通宽带、4G/5G、专线上建加密隧道，由中心控制器根据实时探测结果按应用选路 | 便宜、部署快、多线互备 | 质量受公网影响 |
| SASE | 把 SD-WAN 和云端安全（零信任接入、上网过滤）合在一起卖 | 员工在哪都一样安全 | 依赖服务商 |
| Anycast | 多个地方宣告同一个 IP，BGP 把用户带到「路由上最近」的那个 | 就近访问，一个点挂了自动切走 | 路由变化时长连接可能中断 |
| CDN | 把内容缓存到离用户近的节点，配合 DNS 或 Anycast 把用户引过去 | 快、减轻源站压力 | 缓存一致性 |

**SD-WAN 的核心就是一个循环**：探测每条线路（延迟、丢包、抖动）→ 按应用要求打分 → 改写路由。这就是第 19 讲的策略路由加上第 32 讲的主动探测。

### 类比：物流公司选路

专线像自建专用公路；MPLS 像把货交给一家物流公司，它在自己的网里按单号分拣；SD-WAN 像一个调度员，每天看各条路的实时路况，急件走最快的路、普通货走最便宜的路。Anycast 像连锁店：哪里都叫同一个名字，你总是走进最近的那家。

### 和 AI 的关系

- 大模型 API 的入口普遍部署在 CDN 或 Anycast 边缘节点上，先就近完成 TLS 握手，再走优化过的骨干网回到推理集群（第 13 讲）
- 跨地域搬运训练数据和模型权重，常用云厂商之间的专线或内部骨干网

### 动手实践

**第一步：准备环境**。需要第 19 讲的双线环境已搭好，并停掉第 19 讲的健康检查循环：

```bash
docker exec gw-a pkill -f "while true"
docker exec gw-a apk add -q iproute2-tc       # 用来给线路制造延迟和丢包
```

**第二步：SD-WAN 控制程序**。存为 `sdwan.py`：

```python
# 极简 SD-WAN：持续探测两条线路的延迟和丢包，自动把业务流量切到更好的那条
# 在第 19 讲配好双线的 gw-a 上运行：docker cp sdwan.py gw-a:/ && docker exec -it gw-a python3 /sdwan.py
import re, subprocess, time

TARGET = "100.100.100.100/32"                       # 要调度的业务地址
PATHS = {                                           # 线路名：(出接口, 探测对象, 下一跳)
    "ISP1": ("eth0", "203.0.113.100", "203.0.113.100"),
    "ISP2": ("eth2", "198.51.100.100", "198.51.100.100"),
}
HYSTERESIS = 20                                     # 新线路要好出 20 分才切换，避免来回抖动

def measure(iface, host):
    out = subprocess.run(["ping", "-c", "5", "-i", "0.2", "-W", "1", "-I", iface, host],
                         capture_output=True, text=True).stdout
    loss = re.search(r"([\d.]+)% packet loss", out)
    avg = re.search(r"= [\d.]+/([\d.]+)/", out)
    loss = float(loss.group(1)) if loss else 100.0
    rtt = float(avg.group(1)) if avg else 9999.0
    return rtt, loss, rtt + loss * 10               # 打分：每 1% 丢包折算成 10 毫秒

current = None
while True:
    scores = {}
    for name, (iface, host, _) in PATHS.items():
        rtt, loss, score = measure(iface, host)
        scores[name] = score
        print(f"{name}: 延迟 {rtt:.1f} ms，丢包 {loss:.0f}%，得分 {score:.0f}", end="   ")
    best = min(scores, key=scores.get)
    if current is None or (best != current and scores[best] + HYSTERESIS < scores[current]):
        subprocess.run(["ip", "route", "replace", TARGET, "via", PATHS[best][2]])
        print(f"\n>>> 业务流量切换到 {best}", end="")
        current = best
    print()
    time.sleep(2)
```

解析 ping 输出的部分我用几种典型输出（正常、部分丢包、全部丢包）验证过；整个程序需要在实验环境里跑。

**第三步：制造线路劣化**。终端 A 跑 sdwan.py，终端 B：

```bash
docker exec gw-a tc qdisc add dev eth0 root netem delay 80ms loss 5%    # ISP1 变差
docker exec gw-a ip route get 100.100.100.100                          # 几秒后应走 198.51.100.100
docker exec gw-a tc qdisc del dev eth0 root                            # 恢复，观察是否切回
```

**第四步（可选）：Anycast**。在第 20 讲的 FRR 环境里（BGP 已配好），让 r2 和 r3 同时宣告 10.99.99.99：

```bash
for r in r2 r3; do
  docker exec $r vtysh -c "conf t" -c "interface lo" -c "ip address 10.99.99.99/32" \
    -c "router bgp 6500${r#r}" -c "address-family ipv4 unicast" -c "network 10.99.99.99/32"
done
sleep 5
docker exec r1 vtysh -c "show bgp ipv4 unicast 10.99.99.99/32"   # 两条路径，选了哪条？
docker exec h1 traceroute -n 10.99.99.99
docker stop r3 && sleep 10 && docker exec h1 traceroute -n 10.99.99.99   # r3 「宕机」后自动到 r2
docker start r3   # 注意：重启后 r3 的 FRR 配置会丢失，要重新配置
```

**完成标准**

- [ ] 劣化 ISP1 后，sdwan.py 自动切到 ISP2；恢复后切回，并记录整个过程用了几秒
- [ ] 把 HYSTERESIS 改成 0，再给 ISP1 加一个「时好时坏」的抖动（`netem delay 30ms 30ms`），观察业务是否来回切换，并解释这个参数的作用
- [ ] 给 sdwan.py 加「按应用选路」：视频会议要求丢包 < 1%，文件下载只看延迟（提示：结合第 19 讲的按端口打标记）

### 自测题

1. MPLS 的「标签转发」比普通 IP 路由的「最长前缀匹配」简单在哪里？
2. SD-WAN 的隧道为什么通常要加密？
3. Anycast 为什么特别适合 DNS，却不太适合长时间的下载？

**参考答案**

1. 标签是定长的短编号，精确匹配查表即可；更重要的是路径可以提前规划，不必跟着最短路径走，便于做流量工程。
2. 它跑在公网上，并且承载的是企业内部流量。
3. DNS 是一问一答的短交互，切到另一个节点没关系；长连接中途如果路由变化、包到了另一个节点，那个节点没有这条连接的状态，连接就会被重置。

---

[← 第 26 讲](lecture-26.md) · [第六部分：网络类型全景](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l27/) · [第 28 讲 →](lecture-28.md)
