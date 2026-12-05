# Ring AllReduce 模拟：N 个节点围成一圈，每个节点有一份长度为 N 的向量（代表 N 块梯度）
N = 4
data = [[(r + 1) * 10 + c for c in range(N)] for r in range(N)]   # 节点 r 的第 c 块
expected = [sum(data[r][c] for r in range(N)) for c in range(N)]
sent = [0] * N   # 每个节点发出的块数

print("初始：", data)
# 阶段 1：Reduce-Scatter。每一步，节点 r 把第 (r - step) 块发给右边邻居，邻居累加
for step in range(N - 1):
    msgs = [((r + 1) % N, (r - step) % N, data[r][(r - step) % N]) for r in range(N)]
    for dst, c, val in msgs:
        data[dst][c] += val
    for r in range(N):
        sent[r] += 1
print("Reduce-Scatter 后：", data)   # 此时节点 r 的第 (r + 1) 块已经是全体之和

# 阶段 2：All-Gather。每一步，节点 r 把已完成的第 (r + 1 - step) 块发给右边邻居，邻居直接覆盖
for step in range(N - 1):
    msgs = [((r + 1) % N, (r + 1 - step) % N, data[r][(r + 1 - step) % N]) for r in range(N)]
    for dst, c, val in msgs:
        data[dst][c] = val
    for r in range(N):
        sent[r] += 1
print("All-Gather 后：", data)

assert all(row == expected for row in data), "结果不对"
print("每个节点都得到了总和：", expected)
print(f"每个节点发送了 {sent[0]} 块，即 2(N-1)/N = {2 * (N - 1) / N:.2f} 倍的数据量")
