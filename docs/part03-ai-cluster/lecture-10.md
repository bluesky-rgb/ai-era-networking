# 第 10 讲：InfiniBand vs RoCE

**实践目标：用一个 Python 模拟器，亲眼看到同一场拥塞在「直接丢包」「PFC 暂停」「ECN 降速」三种处理方式下的不同后果，包括 PFC 如何连累无辜流量；再抓一个真实的 RoCEv2 包拆开看。**

**核心问题：两条技术路线各自赢在哪里？** InfiniBand 生来就为高性能计算设计，省心；RoCE 把同样的传输搬到以太网上，生态更开放，但要花力气让以太网「不丢包」。

### 核心概念

|  | InfiniBand | RoCEv2 |
| --- | --- | --- |
| 各层协议 | 从物理层到传输层整套自成体系 | 以太网 + IP + UDP（端口 4791）+ IB 传输层 |
| 不丢包的方式 | 信用流控：对端有空位才发，天生无损 | 靠 PFC + ECN 等机制「改造」出无损 |
| 管理方式 | 子网管理器集中计算路由 | 和普通 IP 网络一样，分布式路由 |
| 特色能力 | 自适应路由、交换机内做归约计算（SHARP） | 与现有数据中心、运维工具、多厂商设备兼容 |
| 主要顾虑 | 供应商集中、需要专门的运维知识 | 无损配置复杂，调不好会出现网络卡顿 |

**让以太网不丢包的三件工具**：

1. **PFC（优先级流控）**：交换机缓存快满时，叫上游「暂停」发某个优先级的流量。是最后一道防线，用多了会出现「一个堵点暂停一片」的连锁反应，甚至死锁
2. **ECN（显式拥塞通知）**：交换机队列变长时在包上打一个标记，而不是丢掉它
3. **DCQCN（拥塞控制算法）**：接收端看到标记就通知发送端，发送端网卡主动降速，把拥塞消灭在 PFC 触发之前

**为什么 RoCE 这么怕丢包**：不少 RDMA 网卡的重传比较粗糙，丢一个包就从那个包开始整段重发（go-back-N），丢包率稍高吞吐就会崩塌。

### 类比：轨道交通 vs 公路

InfiniBand 像专用轨道交通：前方有空位才发车，绝不追尾，调度中心统一指挥。RoCE 像在普通公路上开车队：路网现成、哪里都能到，但要配红绿灯（PFC）和导航提示（ECN），配不好就堵成一片。

### 和 AI 的关系

- 早期大型训练集群以 InfiniBand 为主；近年越来越多超大规模集群采用以太网 RoCE 方案，主要出于规模、成本和供应链多元化的考虑
- 两条路线都在互相学习：以太网方案加入自适应路由和更好的拥塞控制，第 12 讲的 Ultra Ethernet 更是想从根上改掉「依赖无损」这一点

### 动手实践

**第一步（主实验，只需要 Python）：模拟 incast**。存为 `incast.py`。场景是 4 个发送方同时发给 R1 造成拥塞，另有一个「无辜」发送方发给完全不忙的 R2，但它和前面 4 个共用上游的同一条链路。

```python
# 模拟 incast（多对一）拥塞，对比三种处理方式：直接丢包、PFC 暂停、ECN 让发送方降速
# 拓扑：4 个发送方 + 1 个「无辜」发送方 → 交换机 U → 交换机 D → 接收方 R1 / R2
#       4 个发送方都发给 R1（造成拥塞），无辜发送方发给 R2（R2 本身完全不忙）
import sys
from collections import deque

MODE = sys.argv[1] if len(sys.argv) > 1 else "lossy"   # lossy / pfc / ecn
T = 5000           # 模拟多少个时间片
UP_RATE = 8        # U → D 链路每个时间片能送几个包
D_BUF = 50         # D 上通往 R1 的队列最多放几个包
XOFF, XON = 40, 20 # PFC：队列超过 40 就叫 U 暂停，降到 20 以下再恢复
ECN_K = 10         # ECN：队列超过 10 就给包打标记

rates = [1.0] * 4  # 4 个 incast 发送方的发送速率（包/时间片）
victim_rate = 0.5
credit = [0.0] * 5
u_queue = deque()  # U 上通往 D 的共享队列（先进先出）
d_r1, d_r2 = deque(), deque()
paused = False
stats = dict(r1=0, r2=0, drop=0, pause_ticks=0)

for t in range(T):
    # 1. 发送方按各自速率往 U 里放包（U 满了就等）
    for i, r in enumerate(rates + [victim_rate]):
        credit[i] += r
        while credit[i] >= 1 and len(u_queue) < 400:
            u_queue.append(("R2", i) if i == 4 else ("R1", i))
            credit[i] -= 1
    # 2. U 往 D 送包，除非被 PFC 暂停
    if paused:
        stats["pause_ticks"] += 1
    else:
        for _ in range(min(UP_RATE, len(u_queue))):
            dst, src = u_queue.popleft()
            if dst == "R2":
                d_r2.append(src)
            elif len(d_r1) >= D_BUF:
                stats["drop"] += 1                    # 队列满，丢包
            else:
                marked = MODE == "ecn" and len(d_r1) > ECN_K
                d_r1.append((src, marked))
    # 3. D 每个时间片给 R1、R2 各送出 1 个包
    if d_r1:
        src, marked = d_r1.popleft()
        stats["r1"] += 1
        if marked:
            rates[src] = max(0.05, rates[src] * 0.5)  # 收到拥塞标记：减速一半
    if d_r2:
        d_r2.popleft()
        stats["r2"] += 1
    if MODE == "ecn":
        rates = [min(1.0, r + 0.002) for r in rates]  # 没被标记时慢慢加速
    # 4. PFC 判断（pfc 和 ecn 模式都开着 PFC 兜底）
    if MODE in ("pfc", "ecn"):
        if len(d_r1) >= XOFF:
            paused = True
        elif len(d_r1) <= XON:
            paused = False

print(f"模式：{MODE}")
print(f"  R1（incast 目的地）吞吐：{stats['r1'] / T:.2f} 包/时间片（上限 1.00）")
print(f"  丢包：{stats['drop']} 个")
print(f"  U 被暂停的时间：{stats['pause_ticks'] / T:.0%}")
print(f"  无辜流量到 R2 的吞吐：{stats['r2'] / T:.2f} 包/时间片（它想要 {victim_rate:.2f}）")
```

依次运行 `python3 incast.py lossy`、`python3 incast.py pfc`、`python3 incast.py ecn`。我跑出的结果如下（这是玩具模型，数字只用来看趋势）：

| 模式 | R1 吞吐 | 丢包 | 上游被暂停 | 无辜流量到 R2 |
| --- | --- | --- | --- | --- |
| lossy（直接丢） | 1.00 | 14951 | 0% | 0.50，不受影响 |
| pfc | 1.00 | 0 | 87% | 0.01，几乎被卡死 |
| ecn（+ PFC 兜底） | 0.80 | 0 | 1% | 0.50，不受影响 |

接着自己动手改参数：把 ECN\_K 改成 30、把减速系数 0.5 改成 0.8，看能不能让 R1 吞吐接近 1.00 又不伤及无辜流量。真实网络里调 DCQCN 参数，就是在做这件事。

**第二步：抓 RoCEv2 包**。在第 9 讲的环境里（最好是两台虚拟机，流量才会真正经过网卡）：

```bash
# 终端 A：在服务端抓 RoCEv2 包
sudo tcpdump -i eth0 -c 200 -w roce.pcap udp port 4791
# 终端 B / C：照第 9 讲跑一次 ib_send_bw
```

用 Wireshark 打开 `roce.pcap`，展开任意一个包，找到 InfiniBand 那一层（Base Transport Header，简称 BTH）。

**第三步（可选）：感受丢包的威力**。在客户端执行 `sudo tc qdisc add dev eth0 root netem loss 0.1%`，再跑一次 `ib_send_bw`，对比带宽；做完用 `sudo tc qdisc del dev eth0 root` 恢复。

**第四步：选型练习**。为每个场景选一条路线并写理由：

| 场景 | 你的选择 | 理由 |
| --- | --- | --- |
| 研究所买 256 张 GPU，希望开箱即用，没有专职网络团队 |  |  |
| 云厂商建数万张 GPU 的集群，已有强大的以太网运维体系 |  |  |
| 企业把推理服务器放进现有数据中心，要和业务网络打通 |  |  |

**完成标准**

- [ ] 用模拟结果解释：为什么 PFC 模式下，发给空闲 R2 的流量反而传不过去（队头阻塞）
- [ ] 说出 lossy 模式虽然 R1 吞吐是 1.00，为什么对 RDMA 仍然是灾难（提示：那些丢掉的包要重传）
- [ ] 调一组 ECN 参数，让 R1 吞吐高于 0.90 且无辜流量保持 0.50
- [ ] 在 BTH 里找到 Opcode、Destination QP、PSN 三个字段，并说出它们分别对应第 9 讲的哪个概念
- [ ] 选型表填完

### 自测题

1. PFC 和 ECN 都在处理拥塞，它们的根本区别是什么？
2. 什么是 PFC 的「队头阻塞」？
3. InfiniBand 的 SHARP 为什么能减少 AllReduce 的网络流量？

**参考答案**

1. PFC 是硬暂停，逐跳生效、不区分是谁造成的拥塞；ECN 是提前通知，让真正的发送方自己降速。
2. 同一个优先级里，去拥塞目的地的流量引发暂停，把去不拥塞目的地的无辜流量也一起卡住。
3. 归约计算在交换机里完成，每张卡只要发一次、收一次结果，不用像 Ring 那样发送约 2 倍数据。

---

[← 第 9 讲](lecture-09.md) · [第三部分：AI 集群网络（重点）](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l10/) · [第 11 讲 →](lecture-11.md)
