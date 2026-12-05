# 对比两种重传方式在丢包时的效率
#   回退 N 帧（go-back-N）：丢了一个包，它后面已经发出的包全部重发（不少传统 RDMA 网卡的做法）
#   选择性重传（selective）：只重发丢掉的那个包（UEC 等新设计的做法）
import random

N = 200_000                     # 要成功送达的包数
random.seed(1)

def go_back_n(p, window):
    sent = delivered = 0
    while delivered < N:
        batch = min(window, N - delivered)
        sent += batch
        lost_at = next((i for i in range(batch) if random.random() < p), None)
        delivered += batch if lost_at is None else lost_at   # 丢包点之后的全部作废
    return N / sent

def selective(p):
    sent = 0
    for _ in range(N):
        sent += 1
        while random.random() < p:   # 只重发这一个包，直到成功
            sent += 1
    return N / sent

print(f"{'丢包率':>8} {'选择性重传':>10} {'回退N, 窗口64':>14} {'回退N, 窗口512':>15}")
for p in (0.0001, 0.001, 0.01, 0.05):
    print(f"{p:>8.2%} {selective(p):>12.0%} {go_back_n(p, 64):>14.0%} {go_back_n(p, 512):>15.0%}")
print("（表中为有效传输比例 = 真正需要的包 / 实际发出的包）")
