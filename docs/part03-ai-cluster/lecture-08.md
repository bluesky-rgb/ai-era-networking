# 第 8 讲：集合通信与 AllReduce

**实践目标：用 Python 模拟一次 Ring AllReduce 并验证结果；再手算出训练一个 70B 模型时，每一步每张 GPU 要在网络上发多少数据。**

**核心问题：训练时 GPU 之间到底在传什么？** 主要是梯度、模型参数和中间激活值，而且是所有 GPU 一起参与的「集合通信」，不是一对一的请求。

### 核心概念

**并行方式决定通信方式**：

| 并行方式 | 怎么拆 | 主要通信 | 特点 |
| --- | --- | --- | --- |
| 数据并行 | 每张卡算不同数据 | 每步结束时 AllReduce 梯度 | 量大，但可以和计算重叠 |
| 张量并行 | 一层的矩阵拆到多张卡 | 每层都要 AllReduce / AllGather | 最频繁，一般只放在机内 NVLink 上 |
| 流水线并行 | 不同层放不同卡 | 相邻阶段之间点对点传激活 | 量小，可跨机 |
| 专家并行（MoE） | 不同专家放不同卡 | All-to-All，每张卡给每张卡发 | 对网络压力最大 |

**常用集合通信原语**：AllReduce（求和后人人拿到结果）、ReduceScatter（求和后每人拿一块）、AllGather（每人贡献一块，人人拿到全部）、Broadcast、All-to-All。NVIDIA GPU 上负责这些的库叫 NCCL。

**Ring AllReduce**：N 张卡围成一个环，数据切成 N 块。先做 N−1 步 ReduceScatter，再做 N−1 步 AllGather。每张卡发送的数据量是：

```latex
\text{发送量} = \frac{2(N-1)}{N} \times S \approx 2S
```

S 是梯度总大小。关键是发送量几乎不随卡数增长，所以带宽上很高效；代价是步数随 N 增长，卡很多时延迟会变大，所以大规模时还会用树形或「机内先归约、机间再归约」的分层算法。

### 类比：围成一圈传纸条算总分

每人手里有自己各科的分数。第一轮，每人把某一科传给右边，右边加上自己的；转一圈后每人手里都有一科的总分。第二轮再转一圈，把各科总分告诉所有人。没有人一次处理全部数据，也没有人空闲。

### 和 AI 的关系

- 通信时间如果不能被计算「盖住」，GPU 就在空等。网络带宽和尾延迟直接决定 GPU 的利用率
- 张量并行放机内、数据并行和流水线并行跨机，这种分工就是由第 11 讲讲的「机内带宽远大于机间带宽」决定的
- MoE 模型流行后，All-to-All 流量增多，对第 6 讲的负载均衡要求更高

### 动手实践

**第一步：运行 Ring AllReduce 模拟**。存为 `ring.py`，运行 `python3 ring.py`。

```python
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
```

我在 N = 4 时跑过这段代码，最后每个节点都得到 \[100, 104, 108, 112\]，发送量为 1.5 倍。你可以把 N 改成 8 和 64，看发送量是否趋近 2 倍。

**第二步：手算通信量**。假设纯数据并行、梯度用 BF16（每个参数 2 字节）、每张 GPU 一张 400 Gbit/s（= 50 GB/s）网卡、不考虑和计算重叠：

| 模型 | 梯度大小 S | 每卡每步发送 ≈ 2S | 400G 下的通信时间 |
| --- | --- | --- | --- |
| 7B | 14 GB | 28 GB | 约 0.56 秒 |
| 70B |  |  |  |
| 405B |  |  |  |

**进阶（可选，需要多 GPU 云服务器）**：编译 NVIDIA 的 [nccl-tests](https://github.com/NVIDIA/nccl-tests)，运行 `./build/all_reduce_perf -b 8 -e 8G -f 2 -g 8`，观察数据量从小到大时 busbw（总线带宽）怎么变化。

**完成标准**

- [ ] 用自己的话讲清 ReduceScatter 和 AllGather 两个阶段各自做了什么
- [ ] 填完通信量表，并说明为什么真实训练不会真的等这么久（提示：重叠、分层、混合并行）

### 自测题

1. 1024 张卡做 Ring AllReduce，每张卡发送量大约是梯度大小的多少倍？步数是多少？
2. 为什么张量并行一般不跨机器？
3. 一张卡的网络链路比其他卡慢 20%，会对整个 AllReduce 造成什么影响？

**参考答案**

1. 约 2 倍（精确为 2046/1024）；步数 2 × 1023 = 2046 步。
2. 它每一层都要通信，频率和数据量都很高，只有机内 NVLink 的带宽和延迟才承受得住。
3. 环上每一步都要等最慢的一段，整个 AllReduce 大约都慢 20%。

**通信量表答案**：70B 为 140 GB、280 GB、约 5.6 秒；405B 为 810 GB、1620 GB、约 32 秒。

---

[← 第 7 讲](../part02-datacenter/lecture-07.md) · [第三部分：AI 集群网络（重点）](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l08/) · [第 9 讲 →](lecture-09.md)
