# 第 33 讲：流媒体网络——HLS/DASH、RTMP、SRT、WebRTC

**实践目标：用两个模拟器弄懂流媒体最核心的两个权衡——点播的「清晰度 vs 卡顿」和实时通话的「延迟 vs 断续」；再用 ffmpeg 做一个真正的 HLS 视频流，用浏览器播放，并拆开它的播放列表和片段。**

**核心问题：为什么看视频网站可以接受几秒延迟，而视频会议必须压到几百毫秒以内？它们在网络上有什么不同？** 点播和普通直播把视频切成小文件走 HTTP，靠缓冲换稳定；实时互动走 UDP，宁可丢一点也不能等。

### 核心概念

**流媒体协议全景**：

| 场景 | 协议 | 传输 | 典型延迟 | 特点 |
| --- | --- | --- | --- | --- |
| 点播、大规模直播观看 | HLS、DASH | HTTP（TCP 或 QUIC） | 几秒到几十秒；低延迟版本可到 2–5 秒 | 切片 + 播放列表，天然适合 CDN，支持自适应码率 |
| 主播推流到平台 | RTMP | TCP（端口 1935） | 秒级 | 老协议，但推流环节仍大量使用 |
| 广电级远距离传输 | SRT | UDP + 自己的重传 | 亚秒到秒级 | 在丢包的公网上稳定传高码率视频 |
| 视频会议、连麦、云游戏 | WebRTC（底层是 RTP/SRTP） | UDP | 几百毫秒 | 需要 ICE/STUN/TURN 穿透 NAT（第 16 讲），自带拥塞控制 |
| 安防摄像头 | RTSP + RTP | TCP 控制 + UDP/TCP 数据 | 亚秒级 | 设备与录像机之间最常见 |

还有一个值得关注的方向：IETF 正在制定的 Media over QUIC（MoQ），想用 QUIC 同时做到「像 CDN 一样好扩展」和「像 WebRTC 一样低延迟」。

**HLS 是怎么工作的**：服务端把视频切成几秒一个的小文件，再写一个播放列表（.m3u8）；同一段视频往往编码成多个清晰度。播放器先拿列表，再一个一个下载片段，每次根据网络情况决定下一个要哪个清晰度，这就是**自适应码率（ABR）**。

**实时通话的关键是抖动缓冲**：包到达的间隔忽快忽慢，接收方先攒一小段再匀速播放。缓冲越大越不容易断续，但对话的延迟也越大；超过约 150–200 毫秒的单向延迟，人就会明显感到「抢话」。

### 类比：快递连载小说 vs 打电话

HLS 像把一部小说拆成一章一章寄给你，你手里放着几章存货慢慢读，网络差就寄简装版（低清晰度）。打电话则不能存货，对方说一句你必须马上听到，听漏一个字也好过等半秒。

### 和 AI 的关系

- 实时语音 AI 助手、数字人、AI 实时翻译普遍跑在 WebRTC 上，要把网络延迟、模型首字延迟（第 13 讲）和语音合成时间加在一起压到人能接受的范围
- AI 生成的视频、直播字幕、视频理解等服务，都要从流媒体管线里取帧或往里推流
- 大模型的「流式输出」（SSE）和视频流是同一个思路：生成一点就发一点，用户无需等完整结果

### 动手实践

**第一步：点播——自适应码率模拟**。存为 `abr.py`：

```python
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
```

我跑出的结果：按带宽选平均 3.57 Mbit/s、卡顿 5.7 秒、切换 14 次；按缓冲选平均 4.39 Mbit/s、卡顿 0.1 秒、切换 22 次。前者在「进地铁」时反应慢了半拍，用光了缓冲；后者更稳，但清晰度跳得更频繁。

**第二步：实时通话——抖动缓冲模拟**。存为 `rtp_sim.py`：

```python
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
```

我跑出的结果：缓冲 20 ms 时有 13.2% 的语音听不到；40 ms 时 4.6%；80 ms 时 1.5%；120 ms 时 1.0%（只剩网络本身的丢包），但端到端延迟已到 160 ms。

**第三步：做一个真的 HLS 流**（需要 netlab 镜像；容器要能上网安装 ffmpeg）：

```bash
docker run -d --name media -p 8080:8080 netlab sleep infinity
docker exec media apk add -q ffmpeg
# 用 ffmpeg 自带的测试画面生成 30 秒视频，切成 2 秒一个的 HLS 片段
docker exec media sh -c "mkdir -p /hls && cd /hls && ffmpeg -loglevel error -f lavfi -i testsrc=size=640x360:rate=25 \
  -t 30 -c:v libx264 -g 50 -f hls -hls_time 2 -hls_playlist_type vod index.m3u8"
docker exec -d media sh -c "cd /hls && python3 -m http.server 8080"

curl -s http://localhost:8080/index.m3u8                   # 看播放列表
curl -s -o /dev/null -w "%{size_download} 字节，用时 %{time_total} 秒\n" http://localhost:8080/index0.ts
```

在 Mac 上可以直接用 Safari 打开 http://localhost:8080/index.m3u8 播放；其他系统可以用 VLC 的「打开网络串流」。做完清理：`docker rm -f media`。

**完成标准**

- [ ] 跑通 abr.py，把带宽轨迹改成更恶劣的情况（比如反复在 8 和 0.6 之间跳），写一个能兼顾清晰度和不卡顿的新规则
- [ ] 用 rtp\_sim.py 的结果选一个合适的抖动缓冲，并说明理由
- [ ] 播放自己生成的 HLS 流，并解释 .m3u8 里每一行的含义
- [ ] 画出一次 WebRTC 视频通话会用到的网络环节（信令服务器、STUN、TURN、双方直连或中继），并标出对应第几讲

### 自测题

1. 为什么 HLS 特别适合 CDN，而 WebRTC 不太适合？
2. 视频会议里对方画面突然变糊但不卡，网络上可能发生了什么？
3. 网络丢包 3% 时，SRT 和普通 TCP 推流哪个更稳？为什么？

**参考答案**

1. HLS 片段就是普通的 HTTP 文件，可以被任意缓存和分发；WebRTC 是双方之间有状态的实时会话，大规模分发要靠专门的媒体服务器（SFU）。
2. 拥塞控制检测到带宽不足或丢包，让对方编码器降低了码率。
3. SRT。它在 UDP 上只重传丢掉的包，并有固定延迟上限；TCP 遇到丢包会大幅减速（第 3 讲），推流就会卡住。

---

[← 第 32 讲](../part07-routing-probing/lecture-32.md) · [扩展讲：流媒体网络](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l33/) · [第 34 讲 →](../part08-protocols-deep-dive/lecture-34.md)
