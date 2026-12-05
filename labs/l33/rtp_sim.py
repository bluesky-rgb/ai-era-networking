# 实时音视频（RTP 方式）模拟：每 20 毫秒发一个语音包，网络有抖动和丢包
# 接收方用「抖动缓冲」先攒一会儿再播放；缓冲太小会因包迟到而断续，太大会让对话有延迟
import random

random.seed(3)
N, INTERVAL = 3000, 20                 # 3000 个包，每 20 ms 一个（共 60 秒语音）
BASE, LOSS = 40, 0.01                  # 基础单程延迟 40 ms，丢包 1%

arrivals = {}
for seq in range(N):
    if random.random() < LOSS:
        continue                       # 网络丢包
    if random.random() < 0.95:
        delay = BASE + random.expovariate(1 / 8)   # 大多数包：平均只多 8 ms
    else:
        delay = BASE + random.uniform(0, 90)       # 少数包：被排队拖慢，最多多 90 ms
    arrivals[seq] = seq * INTERVAL + delay

# RFC 3550 定义的到达间隔抖动（RTP 接收报告里填的就是它）
j, prev = 0.0, None
for seq in sorted(arrivals):
    transit = arrivals[seq] - seq * INTERVAL
    if prev is not None:
        j += (abs(transit - prev) - j) / 16
    prev = transit
print(f"网络丢包 {1 - len(arrivals) / N:.1%}，RFC 3550 抖动估计 {j:.1f} ms\n")

print(f"{'抖动缓冲':>8} {'端到端延迟':>10} {'因迟到被丢弃':>12} {'总的听不到':>10}")
for buf in (0, 20, 40, 80, 120):
    playout = BASE + buf                        # 第 seq 个包在 seq*20 + playout 时刻播放
    late = sum(1 for s, t in arrivals.items() if t > s * INTERVAL + playout)
    missing = (N - len(arrivals) + late) / N
    print(f"{buf:>6} ms {playout:>8} ms {late / N:>12.1%} {missing:>12.1%}")
