# 队头阻塞模拟：一条连接上同时传 4 个文件（流），对比 TCP（HTTP/2）与 QUIC（HTTP/3）
# TCP 只保证「整条连接」按顺序交付：丢一个包，后面所有流的包都得等它重传到了才能交给应用
# QUIC 按「流」分别保证顺序：丢一个包，只有它所在的那个流需要等
import random

STREAMS, PER_STREAM = 4, 200          # 4 个流，每个 200 个包，轮流交错发送
TX, OWD, RTT = 0.1, 20.0, 40.0        # 每 0.1 ms 发一个包，单程 20 ms，重传要多等约 1 个 RTT

def run(loss, seed=1):
    random.seed(seed)
    pkts = []                                       # (流号, 到达时间)
    for i in range(STREAMS * PER_STREAM):
        arrive = i * TX + OWD + (RTT if random.random() < loss else 0)
        pkts.append((i % STREAMS, arrive))
    tcp_wait = quic_wait = 0.0
    tcp_ready = 0.0
    quic_ready = [0.0] * STREAMS
    for stream, arrive in pkts:                     # 按发送顺序，算每个包「能交给应用」的时刻
        tcp_ready = max(tcp_ready, arrive)          # TCP：要等前面所有包都到
        quic_ready[stream] = max(quic_ready[stream], arrive)   # QUIC：只等本流前面的包
        tcp_wait += tcp_ready - arrive
        quic_wait += quic_ready[stream] - arrive
    n = len(pkts)
    return tcp_wait / n, quic_wait / n

print(f"{'丢包率':>6} {'TCP 平均额外等待':>14} {'QUIC 平均额外等待':>15}")
for loss in (0.0, 0.001, 0.01, 0.03):
    t, q = run(loss)
    print(f"{loss:>6.1%} {t:>12.2f} ms {q:>13.2f} ms")
