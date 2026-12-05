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
