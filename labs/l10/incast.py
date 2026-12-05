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
