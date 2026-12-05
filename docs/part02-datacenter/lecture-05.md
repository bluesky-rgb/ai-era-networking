# 第 5 讲：Spine-Leaf 与 Clos 拓扑

**实践目标：为一个 1024 张 GPU 的集群设计两层 Spine-Leaf 网络，算出交换机数量、线缆数量和收敛比，并判断它最多能扩到多大。**

**核心问题：几万台服务器怎么连，才能保证任意两台之间都一样快？** 答案是不用一台巨型交换机，而是用很多台小交换机搭成「每个下层都连每个上层」的结构。

### 核心概念

**传统三层树**（核心-汇聚-接入）为「用户访问服务器」的南北向流量设计，越往上带宽越紧张。现代数据中心大部分流量是服务器之间的东西向流量，AI 训练更是几乎全部如此。

**Spine-Leaf（两层 Clos）**：

- Leaf 交换机接服务器，Spine 交换机只接 Leaf
- 每台 Leaf 连到每一台 Spine
- 任意两台不同 Leaf 下的服务器，路径都是 Leaf → Spine → Leaf，而且有多少台 Spine 就有多少条等长路径
- 带宽不够就加 Spine，端口不够就加 Leaf

```mermaid
flowchart TB
  S1[Spine 1] --- L1[Leaf 1]
  S1[Spine 1] --- L2[Leaf 2]
  S1[Spine 1] --- L3[Leaf 3]
  S1[Spine 1] --- L4[Leaf 4]
  S1[Spine 1] --- L5[Leaf 5]
  S1[Spine 1] --- L6[Leaf 6]
  S2[Spine 2] --- L1[Leaf 1]
  S2[Spine 2] --- L2[Leaf 2]
  S2[Spine 2] --- L3[Leaf 3]
  S2[Spine 2] --- L4[Leaf 4]
  S2[Spine 2] --- L5[Leaf 5]
  S2[Spine 2] --- L6[Leaf 6]
  S3[Spine 3] --- L1[Leaf 1]
  S3[Spine 3] --- L2[Leaf 2]
  S3[Spine 3] --- L3[Leaf 3]
  S3[Spine 3] --- L4[Leaf 4]
  S3[Spine 3] --- L5[Leaf 5]
  S3[Spine 3] --- L6[Leaf 6]
  S4[Spine 4] --- L1[Leaf 1]
  S4[Spine 4] --- L2[Leaf 2]
  S4[Spine 4] --- L3[Leaf 3]
  S4[Spine 4] --- L4[Leaf 4]
  S4[Spine 4] --- L5[Leaf 5]
  S4[Spine 4] --- L6[Leaf 6]
```

任意两台不同 Leaf 下的服务器之间都有 4 条等长路径，少一台 Spine 只少 1/4 带宽，不会断网。

**收敛比**：Leaf 往下的总带宽 ÷ 往上的总带宽。一般业务网络常用 3:1，AI 训练网络通常要求 1:1（无收敛），因为所有 GPU 会同时全速通信。

**规模上限由交换机端口数（radix）决定**。用 k 口交换机搭无收敛网络：

| 结构 | 最多接入多少端口 | k = 64 时 | k = 128 时 |
| --- | --- | --- | --- |
| 两层（Spine-Leaf） | k² / 2 | 2,048 | 8,192 |
| 三层（Fat-tree） | k³ / 4 | 65,536 | 524,288 |

一颗 51.2 Tbit/s 的交换芯片可以提供 64 个 800G 或 128 个 400G 端口，所以越高端的芯片能用越少的层数连越多 GPU。

**轨道优化（rail-optimized）**：AI 集群常把每台服务器的第 1 张 GPU 都接到同一组 Leaf，第 2 张接另一组，以此类推。这样同号 GPU 之间通信只过一台 Leaf，最大的一类流量不用上 Spine。

### 类比：地铁换乘

Leaf 是各个小区的地铁站，Spine 是几条干线。每个站都能上每一条干线，所以任意两站之间都是「上干线、下干线」两步，干线越多越不挤。

### 和 AI 的关系

- 训练集群的网络成本里，交换机和光模块占大头；少一层就少一大批光模块和跳数
- 跳数越少，延迟越低、丢包点越少，这就是为什么厂商不断做更大 radix 的交换芯片

### 动手实践

**第一步：用脚本设计网络**。存为 `clos.py`。它做两件事：按你给的 GPU 数和交换机端口数算出 Leaf、Spine 和线缆数量；再把网络搭成一张图，数出两台 Leaf 之间有几条路，并模拟一台 Spine 故障。

```python
# Spine-Leaf 设计计算器 + 路径验证
# 用法：python3 clos.py <GPU 数> <交换机端口数> [每台 Leaf 下行端口数]
import sys
from itertools import product

gpus = int(sys.argv[1]) if len(sys.argv) > 1 else 1024
k = int(sys.argv[2]) if len(sys.argv) > 2 else 64
down = int(sys.argv[3]) if len(sys.argv) > 3 else k // 2   # 默认一半向下（无收敛）
up = k - down

# ---------- 1. 计算 ----------
leaves = -(-gpus // down)              # 向上取整
uplinks = leaves * up
spines = -(-uplinks // k)
print(f"GPU {gpus} 张，交换机 {k} 口，每台 Leaf {down} 下 / {up} 上")
print(f"收敛比 {down / up:.2f}:1")
if leaves > k:
    print(f"需要 {leaves} 台 Leaf，但每台 Spine 只有 {k} 口，两层装不下，必须三层")
    sys.exit()
print(f"Leaf {leaves} 台，Spine {spines} 台")
if up % spines == 0:
    print(f"每台 Leaf 到每台 Spine {up // spines} 根线")
else:
    print(f"注意：每台 Leaf 的 {up} 根上行线不能平均分给 {spines} 台 Spine，实际设计要调整数量")
print(f"线缆：GPU-Leaf {gpus} 根 + Leaf-Spine {uplinks} 根 = {gpus + uplinks} 根")
print(f"两层最大容量（同样配置）：{k * down} 张 GPU")

# ---------- 2. 搭图并数路径 ----------
links = {(f"L{l}", f"S{s}") for l, s in product(range(leaves), range(spines))}

def paths(src_leaf, dst_leaf, dead=()):
    # 两台不同 Leaf 之间的路径 = 经过任意一台活着的 Spine
    return [(src_leaf, f"S{s}", dst_leaf) for s in range(spines)
            if f"S{s}" not in dead
            and (src_leaf, f"S{s}") in links and (dst_leaf, f"S{s}") in links]

p = paths("L0", f"L{leaves - 1}")
print(f"\nL0 到 L{leaves - 1} 的等价路径：{len(p)} 条，例如 {' → '.join(p[0])}")
dead = ("S0",)
p2 = paths("L0", f"L{leaves - 1}", dead)
print(f"Spine S0 故障后：还剩 {len(p2)} 条，跨 Leaf 带宽剩 {len(p2) / len(p):.0%}")
```

**第二步：跑例题**。`python3 clos.py 1024 64` 对应「1024 张 GPU、每张一张 400G 网卡、64 × 400G 交换机、无收敛」。我跑的结果是 32 台 Leaf、16 台 Spine、2048 根线缆，两台 Leaf 之间有 16 条等价路径，坏一台 Spine 后带宽剩 94%。

**第三步：自己改参数**。先手算一遍，再用脚本核对：

- `python3 clos.py 1024 64 48`：改成 3:1 收敛，省了多少台 Spine 和多少根线？脚本还会提示一个「不能平均分配」的问题，想想怎么调
- 按下表两行跑脚本

**练习**：用脚本跑下面两题，把结果填进表里。

| 场景 | Leaf 数 | Spine 数 | 线缆数 | 收敛比 | 两层能否装下 |
| --- | --- | --- | --- | --- | --- |
| 4096 GPU，64 口交换机，无收敛 |  |  |  |  |  |
| 4096 GPU，128 口交换机，无收敛 |  |  |  |  |  |

**进阶（可选，需要 Linux）**：用 [containerlab](https://containerlab.dev/) 配合开源路由软件 FRR，搭 2 台 Spine + 2 台 Leaf，在 Leaf 之间跑 BGP，然后在 Leaf 上看路由表，应该能看到去对面 Leaf 的网段有两条等价路由——这就是下一讲的 ECMP。

**完成标准**

- [ ] 例题的手算结果和脚本输出一致
- [ ] 练习表填完，并能解释第一行为什么必须用三层
- [ ] 对比 1:1 和 3:1 两种设计，用一句话说明「为什么 AI 网络宁可多花钱也要无收敛」

### 自测题

1. 一台 Leaf 48 口向下、各 100G，16 口向上、各 100G，收敛比是多少？
2. 一台 Spine 宕机，例题中的网络会怎样？
3. 轨道优化主要减少了哪一层的流量？

**参考答案**

1. 4800G ÷ 1600G = 3:1。
2. 仍然连通，只是跨 Leaf 带宽少了 1/16。
3. Spine 层。

**练习答案**：64 口时两层最多 2048 口，装不下 4096，必须三层。128 口时每台 Leaf 64 下 64 上，需要 64 台 Leaf、上行 4096 条、Spine 4096 ÷ 128 = 32 台，线缆 8192 根，收敛比 1:1，两层可以装下。

---

[← 第 4 讲](../part01-foundations/lecture-04.md) · [第二部分：数据中心网络](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l05/) · [第 6 讲 →](lecture-06.md)
