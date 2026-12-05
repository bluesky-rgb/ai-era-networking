# 第 54 讲：高可用与 QoS

**实践目标：用模拟实验看清三件事——限速（policing）和整形（shaping）对突发流量的差别有多大；严格优先调度为什么会「饿死」低优先级流量；从链路断开到被发现，默认的 BGP、OSPF、VRRP 和 BFD 各要多久。再在 Docker 里用 keepalived 做一次网关故障切换，数一数丢了几个包。**

**核心问题：设备一定会坏，链路一定会拥塞。高可用回答「坏了怎么办、多快能切走」，QoS 回答「挤的时候先保谁」。** 这两件事以前在 RoCE（第 10 讲）、动态路由（第 20 讲）里零星出现过，这一讲把它们系统地补齐。

### 使用场景

- **网关不能单点**：一个网段的服务器都把默认网关指向同一个 IP，这台路由器一坏全网段断网。VRRP 让两台路由器共用一个虚拟 IP，主坏了备接管
- **上联不能单线**：服务器用两根网线分别接两台交换机（LACP + MLAG），坏一根线或一台交换机都不断网，平时两根线还能一起分担流量
- **快速切换**：BGP、OSPF 的默认超时是几十秒到几分钟，对于 AI 训练和在线服务来说太长了，需要 BFD 做毫秒级的故障检测
- **拥塞时的取舍**：语音和视频会议、存储复制、模型训练、备份共用一条链路时，要按业务价值分配带宽；运营商对用户限速、云厂商对实例限带宽，用的都是令牌桶

### 交互流程

**VRRP 网关冗余**

1. 两台路由器配同一个虚拟 IP（如 10.0.0.1）和各自的优先级。优先级高的成为 **Master**，它对虚拟 IP 的 ARP 请求做应答，用一个专门的虚拟 MAC 地址
2. Master 每秒组播一次「我还活着」的通告
3. Backup 连续约 3 个通告周期收不到，就认为 Master 挂了，自己升为 Master，并发送**免费 ARP**，让交换机和所有主机立刻把虚拟 IP 指向自己——这和第 43 讲的 ARP 欺骗用的是同一个机制，只是这一次是合法的
4. 服务器的网关配置一个字都不用改

**BFD 快速检测**：两台设备之间以几十毫秒甚至几毫秒为间隔互发极小的探测包，连续丢几个就判定「路径断了」，立即通知 BGP / OSPF / 静态路由撤掉这条路径。路由协议自己不需要把保活计时器调得很短——检测交给 BFD，路由协议只负责「断了之后怎么办」。

**LACP 与 MLAG**：LACP 把多根物理链路捆成一根逻辑链路，两端通过协议协商并持续确认每根成员链路都活着；流量按五元组哈希分到不同成员上（和第 6 讲的 ECMP 一样，单条流不会被拆开）。普通 LACP 要求两端各是一台设备；**MLAG**（多机箱链路聚合）让两台交换机对服务器「假装」成一台，于是服务器的两根线可以分别接到两台交换机上。

**QoS 的四个步骤**

1. **分类**：按端口、地址、协议识别出这是哪类流量
2. **标记**：在 IP 头的 DSCP 字段（或以太网的 802.1p 优先级）里打上标签，下游设备直接看标签，不用重复分类
3. **排队与调度**：不同标签进不同队列，出口按规则决定先发哪个队列
4. **限速与整形**：用令牌桶限制某类流量的速率；队列快满时提前随机丢包（WRED）或打 ECN 标记，通知发送方降速

### 关键机制

**令牌桶**：桶以固定速率加入令牌，最多存「桶深」那么多；发一个字节消耗一个令牌。平均速率由加令牌的速度决定，允许的突发大小由桶深决定。令牌不够时，**限速**直接丢包，**整形**把包放进队列等令牌。

**几种调度方式**

| 调度 | 做法 | 优点 | 风险 |
| --- | --- | --- | --- |
| 严格优先（SP） | 高优先级队列不空，低优先级永远不发 | 语音等关键流量延迟最低 | 高优先级流量一多，低优先级被完全「饿死」 |
| 加权轮转（WRR / DRR） | 按权重轮流从各队列取数据，DRR 按字节记账，大包小包都公平 | 每类都能保底拿到一定比例 | 关键流量的延迟不如严格优先低 |
| 混合 | 少量关键流量走严格优先并限速，其余按权重轮转 | 兼顾 | 配置复杂 |

- **故障检测时间决定了「坏了以后损失多大」**：在 400G 链路上，BGP 默认要 180 秒才能发现邻居失联，期间可能有几 TB 数据被送进黑洞；BFD 50 ms 检测则只损失几 GB
- **快速检测的代价是误判**：间隔太短、倍数太小，CPU 一忙或者链路偶发抖动就会被误判为故障，导致路由来回震荡。所以 BFD 的毫秒级检测最好由硬件或专门的线程实现，并配合抑制震荡的机制
- **冗余要真的「独立」**：两条上联走同一根光缆、两台交换机接同一路电、两个 BGP 出口在同一个运营商机房——平时看着是冗余，真出事时一起坏。这叫**共享风险组**，是高可用设计里最容易被忽略的地方
- **QoS 在 AI 网络里的特殊形态**：RoCE 网络会给 RDMA 流量单独一个无损队列（配 PFC），给控制和管理流量另一个队列，避免训练流量把监控和存储饿死（第 10 讲）

### 动手实践

**第一步：模拟令牌桶、队列调度和故障检测时间**。存为 `qos_ha.py`：

```python
# QoS 与高可用的三个核心算法：令牌桶（限速/整形）、队列调度（严格优先 vs 按权重轮转）、故障检测时间
# 用法：python3 qos_ha.py
import collections

# ---- 1. 令牌桶：桶里每毫秒加 rate 个令牌，最多存 burst 个；发 1 字节花 1 个令牌 ----
def token_bucket(arrivals, rate, burst, shape):
    tokens, queue, sent, dropped, delays = burst, collections.deque(), 0, 0, []
    for t, pkts in enumerate(arrivals):                       # 每个时间片（1 ms）进来若干个包
        tokens = min(burst, tokens + rate)
        queue.extend((t, size) for size in pkts)
        while queue and tokens >= queue[0][1]:                 # 令牌够就发
            t0, s = queue.popleft(); tokens -= s; sent += s; delays.append(t - t0)
        if not shape:                                          # 限速（policing）：令牌不够的直接丢
            dropped += sum(s for _, s in queue); queue.clear()
    return sent, dropped, max(delays or [0])
burst_traffic = [[1500] * 6 if t % 10 == 0 else [] for t in range(100)]   # 每 10 ms 突发 6 个 1500 字节的包
print("令牌桶：限速 1000 字节/ms，桶深 4000 字节；流量平均 900 字节/ms（没超速）、但每 10 ms 一次 9000 字节的突发")
for shape in (False, True):
    sent, dropped, d = token_bucket(burst_traffic, 1000, 4000, shape)
    print(f"  {'整形（排队等令牌）' if shape else '限速（超出就丢）':10}：送出 {sent:6} 字节，丢弃 {dropped:6} 字节，"
          f"最大额外延迟 {d} ms{'（还有 ' + str(90000 - sent - dropped) + ' 字节在队列里）' if sent + dropped < 90000 else ''}")

# ---- 2. 队列调度：出口 10 个单位/时隙，三类流量各自排队 ----
def schedule(policy, slots=100, cap=10):
    demand = {"语音": 2, "训练流量": 8, "备份": 8}               # 每个时隙每类新到达多少
    weights = {"语音": 1, "训练流量": 3, "备份": 1}
    q, got, deficit = dict.fromkeys(demand, 0), dict.fromkeys(demand, 0), dict.fromkeys(demand, 0)
    for _ in range(slots):
        for k, v in demand.items(): q[k] += v
        left = cap
        if policy == "严格优先":
            for k in demand:                                     # 按顺序：前面的队列不空，后面的永远轮不到
                n = min(q[k], left); q[k] -= n; got[k] += n; left -= n
        else:                                                    # 赤字轮转（DRR）：每轮按权重给配额，用不完可攒到下轮
            for k in demand:
                deficit[k] += weights[k] * cap / sum(weights.values())
                n = min(q[k], int(deficit[k]), left); q[k] -= n; got[k] += n; deficit[k] -= n; left -= n
                if q[k] == 0: deficit[k] = 0
    return {k: f"{got[k] / slots:4.1f}" for k in demand}
print("\n队列调度（出口每时隙 10 个单位；需求：语音 2、训练流量 8、备份 8，总需求超出 1.8 倍）")
for p in ("严格优先", "加权轮转 1:3:1"):
    print(f"  {p:12} 每时隙实际得到：{schedule(p)}")

# ---- 3. 链路或设备坏了，多久能发现？（检测时间 ≈ 发送间隔 × 允许连续丢失的次数） ----
print("\n故障检测时间：")
for name, interval_ms, mult in (("BGP 默认保活（hold 180 秒）", 60000, 3), ("OSPF 默认（dead 40 秒）", 10000, 4),
                                ("VRRP 默认（通告 1 秒，约 3 次）", 1000, 3), ("BFD 50 ms × 3", 50, 3),
                                ("BFD 3.3 ms × 3（硬件实现）", 3.3, 3)):
    t = interval_ms * mult
    print(f"  {name:22} → {t / 1000:7.3f} 秒；按 400G 算，期间约有 {t / 1000 * 400 / 8:9.1f} GB 数据发往一个坏掉的下一跳")
```

我在本机实测的输出：

```text
令牌桶：限速 1000 字节/ms，桶深 4000 字节；流量平均 900 字节/ms（没超速）、但每 10 ms 一次 9000 字节的突发
  限速（超出就丢）  ：送出  30000 字节，丢弃  60000 字节，最大额外延迟 0 ms
  整形（排队等令牌） ：送出  90000 字节，丢弃      0 字节，最大额外延迟 5 ms

队列调度（出口每时隙 10 个单位；需求：语音 2、训练流量 8、备份 8，总需求超出 1.8 倍）
  严格优先         每时隙实际得到：{'语音': ' 2.0', '训练流量': ' 8.0', '备份': ' 0.0'}
  加权轮转 1:3:1   每时隙实际得到：{'语音': ' 2.0', '训练流量': ' 6.0', '备份': ' 2.0'}

故障检测时间：
  BGP 默认保活（hold 180 秒）   → 180.000 秒；按 400G 算，期间约有    9000.0 GB 数据发往一个坏掉的下一跳
  OSPF 默认（dead 40 秒）     →  40.000 秒；按 400G 算，期间约有    2000.0 GB 数据发往一个坏掉的下一跳
  VRRP 默认（通告 1 秒，约 3 次）  →   3.000 秒；按 400G 算，期间约有     150.0 GB 数据发往一个坏掉的下一跳
  BFD 50 ms × 3          →   0.150 秒；按 400G 算，期间约有       7.5 GB 数据发往一个坏掉的下一跳
  BFD 3.3 ms × 3（硬件实现）   →   0.010 秒；按 400G 算，期间约有       0.5 GB 数据发往一个坏掉的下一跳
```

读法：

- **令牌桶**：这条流的平均速率（900 字节/ms）其实没有超过限额（1000 字节/ms），只是来得一阵一阵。限速的做法丢掉了三分之二的数据——如果这是 TCP 流，它会以为网络严重拥塞而大幅降速，实际吞吐远低于限额；整形只多了最多 5 ms 的延迟，一个字节都没丢。**所以运营商侧做限速时，桶深一定要配够；能整形的地方尽量整形**
- **调度**：严格优先下，「训练流量」吃光了语音之后剩下的全部带宽，「备份」一个单位都拿不到；加权轮转按 1:3:1 给每类保底
- **故障检测**：同一次断线，默认的 BGP 要等 3 分钟才发现，BFD 只要 150 毫秒。这就是生产网络几乎都给 BGP 配上 BFD 的原因

**第二步：用 keepalived 做一次网关切换**（需要 Docker，未在本机实测）

```bash
docker network create --subnet 10.50.0.0/24 halab
for r in r1 r2; do
  docker run -d --name $r --hostname $r --network halab --cap-add NET_ADMIN --cap-add NET_BROADCAST netlab sleep infinity
  docker exec $r apk add --no-cache keepalived >/dev/null
done
docker run -d --name client --network halab --cap-add NET_ADMIN netlab sleep infinity

# r1 优先级 150，r2 优先级 100；虚拟 IP 10.50.0.254
for pair in "r1 150" "r2 100"; do set -- $pair
  docker exec $1 sh -c "cat > /etc/keepalived/keepalived.conf <<EOF
vrrp_instance GW {
  state BACKUP
  interface eth0
  virtual_router_id 51
  priority $2
  advert_int 1
  virtual_ipaddress { 10.50.0.254/24 }
}
EOF
keepalived -n -l -f /etc/keepalived/keepalived.conf &"
done
sleep 5
docker exec r1 ip addr show eth0 | grep 10.50.0.254        # 虚拟 IP 在 r1 上

# 客户端每 0.2 秒 ping 一次虚拟 IP，期间把 r1 停掉
docker exec -d client sh -c 'ping -i 0.2 -c 100 10.50.0.254 > /tmp/ping.log'
sleep 3; docker stop r1
sleep 20; docker exec client tail -3 /tmp/ping.log        # 看丢了多少个包：应该大约 3 秒的量
docker exec r2 ip addr show eth0 | grep 10.50.0.254        # 虚拟 IP 已经到了 r2
```

在 Linux 上做链路聚合（同样未在本机实测）：`ip link add bond0 type bond mode 802.3ad`，再用 `ip link set eth1 master bond0` 把成员加进去，`cat /proc/net/bonding/bond0` 查看每个成员的 LACP 状态。

**完成标准**

- [ ] 能解释为什么限速会让一条「平均没超速」的流丢掉大量数据
- [ ] 能说出严格优先调度的风险，以及在什么场景下仍然要用它
- [ ] （Docker）完成 VRRP 切换实验，测出丢包时长并和「通告间隔 × 3」对上
- [ ] 能举出一个「看起来冗余、其实共享风险」的例子

### 自测题

1. 云厂商给一台虚拟机限速 1 Gb/s，用户发现大文件传输速度远低于 1 Gb/s，而且 TCP 重传很多。可能的原因是什么？
2. 为什么不直接把 BGP 的保活和超时调到 1 秒和 3 秒，而要另外引入 BFD？
3. 一台服务器用两根线做 LACP 接到同一台交换机上，这算高可用吗？

**参考答案**

1. 很可能是用限速（直接丢包）而不是整形实现的，并且桶深太小。TCP 的突发超过桶深就被丢，触发重传和降速，实际吞吐远低于限额。增大桶深，或在发送端整形，都能改善。
2. BGP 跑在 TCP 上，由控制平面的软件处理，秒级保活会大幅增加 CPU 负担，CPU 一忙就会误判；BFD 是专为检测设计的极简协议，可以由硬件或专用线程处理，做到毫秒级而不影响路由协议本身。分工之后，检测和路由各自做自己擅长的事。
3. 只防住了单根线缆或单个端口的故障，交换机本身是单点，坏了照样断网。要防交换机故障，需要用 MLAG 把两根线分别接到两台交换机上。

---

[← 第 53 讲](lecture-53.md) · [第十部分：硬件、物理基础设施与互联网结构](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l54/) · [第 55 讲 →](lecture-55.md)
