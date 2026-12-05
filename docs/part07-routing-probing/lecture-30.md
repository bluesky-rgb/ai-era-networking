# 第 30 讲：网络探测（一）——自己写 traceroute

**实践目标：用 40 行 Python 写一个能用的 traceroute，在自己的电脑和实验网络里跟系统自带的工具对比；学会正确解读结果里的「\*」、中间跳丢包和路径跳变。**

**核心问题：一个包从我这里到目的地，途经了哪些路由器？哪一段最慢？** 利用 TTL：先发 TTL=1 的包，第一个路由器把它丢掉并回一个「超时」，我们就知道了第一跳是谁；再发 TTL=2……直到目的地自己回应。

### 核心概念

**ICMP：网络的「回执」**。ping 用的是回显请求（类型 8）和回显应答（类型 0）；traceroute 依赖「TTL 超时」（类型 11）和「目的不可达」（类型 3）。ICMP 报文里会附上引起它的那个原始包的开头，所以我们能对上号。

**各种 traceroute**：

| 变体 | 发什么包 | 特点 |
| --- | --- | --- |
| Linux/macOS traceroute（默认） | UDP，端口从 33434 起递增 | 到达后目的地回「端口不可达」 |
| Windows tracert | ICMP 回显请求 | 到达后目的地回「回显应答」 |
| TCP traceroute（`traceroute -T`、tcptraceroute） | TCP SYN，可以发到 443 | 能穿过只放行网页端口的防火墙 |
| MTR | 持续不停地做 traceroute | 给出每一跳的丢包率和延迟分布 |
| Paris traceroute | 保持每个探测包的五元组不变 | 在有 ECMP 的网络里不会在多条路径之间乱跳 |

**解读结果的四个坑**：

1. **「\*」不等于不通**：很多路由器不回或限速回 ICMP，只要后面的跳和目的地正常，就没问题
2. **中间跳丢包、末跳不丢 = 没问题**：路由器把回 ICMP 当成低优先级的工作，忙时就不回；只有「从某一跳开始一直到末跳都丢」才是真丢包
3. **延迟突然变大可能是回程路径不同**：我们只看得到去程，回包可能走了完全不同的路
4. **同一跳出现不同地址**：多半是 ECMP 把不同的探测包分到了不同路径（第 6 讲）

### 类比：逐步放长的风筝线

把风筝线一次放长一段，线在哪里断了，就有人把断头送回来告诉你「线在我这儿用完了」。一段一段放，就把沿途经过的每个人都问出来了。

### 和 AI 的关系

- 训练集群里「某两台机器之间特别慢」时，第一步往往就是查路径，看是不是走到了一台有问题的 Spine
- 用户报「调用 AI 服务很慢」时，MTR 报告能快速区分是用户本地网络、运营商还是服务商的问题

### 动手实践

**第一步：写 traceroute**。存为 `traceroute.py`：

```python
# 自己写一个 traceroute：每次把 TTL 加 1 发一个 UDP 包，看是谁回了「超时」
# 原理：路由器每转发一次就把 TTL 减 1，减到 0 时丢包并回一个 ICMP「超时」，里面带着它自己的地址
# 用法：sudo python3 traceroute.py <目标> [最大跳数]   （需要 root 权限才能收 ICMP）
import socket, sys, time

dest = socket.gethostbyname(sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1")
max_hops = int(sys.argv[2]) if len(sys.argv) > 2 else 30
port = 33434                                   # 传统 traceroute 用的目的端口，通常没人监听
print(f"traceroute 到 {dest}，最多 {max_hops} 跳")

for ttl in range(1, max_hops + 1):
    recv = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP)
    recv.settimeout(2)
    send = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    send.setsockopt(socket.IPPROTO_IP, socket.IP_TTL, ttl)
    start = time.perf_counter()
    send.sendto(b"probe", (dest, port + ttl))
    hop, kind, code = None, None, None
    try:
        while True:
            data, addr = recv.recvfrom(1024)
            icmp_type, icmp_code = data[20], data[21]          # 跳过 20 字节 IP 头
            inner_dst = socket.inet_ntoa(data[44:48])          # ICMP 里附带的「原始包」的目的地址
            if inner_dst == dest and icmp_type in (11, 3):     # 11 = TTL 超时，3 = 目的不可达
                hop, kind, code = addr[0], icmp_type, icmp_code
                break
    except socket.timeout:
        pass
    rtt = (time.perf_counter() - start) * 1000
    print(f"{ttl:2d}  {hop or '*':15s}  {f'{rtt:.1f} ms' if hop else ''}")
    send.close(); recv.close()
    if kind == 3 and hop == dest:               # 目的地自己回了「端口不可达」，说明已经到了
        print("已到达目的地")
        break
    if kind == 3:                               # 中途有设备回「不可达」，通常是被防火墙或策略拦下
        print(f"被 {hop} 拦下（目的不可达，代码 {code}）")
        break
```

我在我的沙箱环境里跑过：到本机、到网关都是 1 跳到达；到 8.8.8.8 时第 2 跳正常回应，第 3 跳被出口防火墙回了「不可达」拦下——这正好演示了脚本如何区分「到了」和「被拦了」。

**第二步：在你的电脑上对比**（macOS/Linux 需要 sudo）：

```bash
sudo python3 traceroute.py www.example.com
traceroute -n www.example.com            # Windows 用 tracert -d www.example.com
```

**第三步：在实验网络里看路径变化**。在第 20 讲的 FRR 环境里（容器内默认是 root）：

```bash
docker cp traceroute.py h1:/
docker exec h1 python3 /traceroute.py 10.3.0.100       # 记下路径
docker network disconnect net13 r1                     # 拔线（需要 r1-r3 之间跑着 OSPF 或 BGP）
sleep 10
docker exec h1 python3 /traceroute.py 10.3.0.100       # 路径变长了一跳
```

**第四步：用 MTR 看丢包分布**。在自己电脑上安装 mtr（macOS `brew install mtr`，Ubuntu `sudo apt install mtr`）：

```bash
sudo mtr -rwnc 50 www.example.com        # 发 50 轮，输出报告
```

**第五步：改成 Paris 风格**。现在脚本每一跳用不同的目的端口（`port + ttl`），在有 ECMP 的网络里，不同的跳可能走了不同的路径。改成所有探测用同一个源端口和目的端口（提示：给 send 套接字 `bind(("", 40000))`，并把端口固定），再想想：这样怎么把 ICMP 回应和它对应的 TTL 对上号？

**完成标准**

- [ ] 自己的脚本和系统 traceroute 在自己电脑上得出相同（或可解释的）路径
- [ ] 在 FRR 环境里用自己的脚本拍到拔线前后的两条路径
- [ ] 在 MTR 报告里找一个「中间跳丢包但末跳不丢」的例子（或说明没有），并解释它为什么不是真正的问题
- [ ] 完成 Paris 风格的修改，并回答对号的问题（提示：IP 头里的标识字段或 UDP 校验和）

### 自测题

1. 为什么 traceroute 的每一行延迟不一定递增？
2. 如果一个防火墙丢弃所有 UDP，用哪种 traceroute 还能探到目的地？
3. 第 17 讲的 VPN 隧道里做 traceroute，会看到公网上的那些路由器吗？

**参考答案**

1. 每一行是一次独立的测量，包含那一跳路由器生成 ICMP 的处理时间（它可能很忙），以及回程路径，而回程路径每一跳可能不同。
2. TCP traceroute（如对 443 端口），或 ICMP 方式的 traceroute。
3. 看不到。内层包被封装在隧道里，TTL 只在隧道两端减，整条公网路径看起来只是一跳。

---

[← 第 29 讲](lecture-29.md) · [第七部分：路由进阶与网络探测](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l30/) · [第 31 讲 →](lecture-31.md)
