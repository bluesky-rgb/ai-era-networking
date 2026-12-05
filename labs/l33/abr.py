# 自适应码率（ABR）模拟：播放器每下载完一个 2 秒的视频片段，就决定下一个片段要什么清晰度
# 对比两种常见思路：按「测到的带宽」选，和按「缓冲区还剩多少」选
import random

LEVELS = [0.5, 1.5, 3.0, 6.0]        # 可选码率（Mbit/s），对应 360p / 720p / 1080p / 4K
SEG = 2.0                            # 每个片段 2 秒
random.seed(7)
# 带宽轨迹（Mbit/s）：前 60 秒宽裕，接着 40 秒进地铁只剩 0.6，最后恢复
trace = [8.0] * 60 + [0.6] * 40 + [5.0] * 100

def bandwidth_at(t):
    return max(0.2, trace[min(int(t), len(trace) - 1)] * random.uniform(0.7, 1.3))

def throughput_rule(est, buf):       # 取「估计带宽 × 0.8」以下最高的码率
    return max([l for l in LEVELS if l <= est * 0.8] or [LEVELS[0]])

def buffer_rule(est, buf):           # 缓冲少于 6 秒用最低档，多于 16 秒用最高档，中间线性
    if buf < 6:
        return LEVELS[0]
    if buf > 16:
        return LEVELS[-1]
    return LEVELS[int((buf - 6) / 10 * (len(LEVELS) - 1))]

def simulate(rule, segments=90):
    t, buf, est, stall, chosen = 0.0, 0.0, 1.0, 0.0, []
    for _ in range(segments):
        level = rule(est, buf)
        size = level * SEG                         # 片段大小（Mbit）
        dl = size / bandwidth_at(t)                # 下载用时
        est = 0.7 * est + 0.3 * (size / dl)        # 平滑后的带宽估计
        if dl > buf:                               # 缓冲用完了还没下完：卡顿
            stall += dl - buf
            buf = 0
        else:
            buf -= dl
        buf += SEG
        t += dl
        chosen.append(level)
        if buf > 30:                               # 缓冲上限 30 秒，满了就等一等
            t += buf - 30
            buf = 30
    switches = sum(1 for a, b in zip(chosen, chosen[1:]) if a != b)
    return sum(chosen) / len(chosen), stall, switches

for name, rule in [("按带宽选", throughput_rule), ("按缓冲选", buffer_rule)]:
    avg, stall, sw = simulate(rule)
    print(f"{name}：平均码率 {avg:.2f} Mbit/s，卡顿 {stall:.1f} 秒，切换清晰度 {sw} 次")
