# 第 11 讲：NVLink 与机内互联

**实践目标：用脚本算出「张量并行一旦跨出 NVLink 域，通信时间会变成多少倍」，并对比普通 8 卡服务器和 NVL72 机柜；再读懂一份 `nvidia-smi topo -m` 连接矩阵，给网卡和 GPU 配对。**

**核心问题：同一台机器里的 8 张 GPU 怎么连？** 不走网卡，也不主要靠 PCIe，而是用专门的 GPU 互联 NVLink 和 NVSwitch。

### 核心概念

**Scale-up 与 Scale-out**：

- **Scale-up（纵向扩展）**：把一组 GPU 连成像一块大 GPU 的「超节点」，带宽极高、距离很近，就是 NVLink 域
- **Scale-out（横向扩展）**：用第 5–10 讲的网络把很多超节点连起来

两者的带宽差一个数量级以上：

| 互联 | 每张 GPU 的带宽 | 换算成单方向 |
| --- | --- | --- |
| 第五代 NVLink（Blackwell） | 1.8 TB/s（双向） | 900 GB/s |
| 第四代 NVLink（Hopper） | 900 GB/s（双向） | 450 GB/s |
| PCIe Gen5 x16 | 约 128 GB/s（双向） | 约 64 GB/s |
| 400G RDMA 网卡 | 400 Gbit/s | 50 GB/s |

官方资料说，一张 Blackwell GPU 支持 18 条 100 GB/s 的 NVLink，合计 1.8 TB/s；前两代分别是 600 GB/s（Ampere）和 900 GB/s（Hopper）。注意厂商常报双向数字，和网卡对比时要先换算成单向。

**NVSwitch**：一种专门的 NVLink 交换芯片，让域内任意两张 GPU 之间都能满带宽通信。以前一个 NVLink 域最多 8 张 GPU（一台服务器）；GB200 NVL72 把一整个机柜的 72 张 GPU 连成一个 NVLink 域，域内总带宽 130 TB/s。

**`nvidia-smi topo -m` 的图例**（从快到慢）：

| 标记 | 含义 |
| --- | --- |
| NV# | 通过 # 条 NVLink 直连 |
| PIX | 经过同一个 PCIe 交换芯片 |
| PXB | 经过多个 PCIe 交换芯片 |
| PHB | 经过 CPU 的 PCIe 主桥 |
| NODE | 同一 CPU 插槽内跨主桥 |
| SYS | 跨 CPU 插槽，最慢 |

### 类比：同一间办公室 vs 跨城开会

NVLink 域内像同一间办公室，转身就能讨论，适合每分钟都要交流的工作（张量并行）。跨机通信像跨城视频会议，只适合定期同步结论（数据并行、流水线并行）。

### 和 AI 的关系

- 并行策略就是按带宽分层来安排的：通信最重的张量并行放在 NVLink 域内，其余跨机
- NVLink 域越大，能放在「办公室内」的模型就越大，这是 NVL72 这类机柜级系统的意义
- 业界也在推 UALink 等开放的 scale-up 标准，作为 NVLink 之外的选择

### 动手实践

**第一步（主实验，只需要 Python）：算张量并行的通信账**。存为 `tp_cost.py`。

```python
# 估算张量并行（TP）的通信时间：TP 组在 NVLink 域内 vs 跨出 NVLink 域
# 模型参数按一个约 70B 规模的 Transformer 粗略设置，只用来比较量级
import sys

HIDDEN = 8192          # 隐藏层宽度
LAYERS = 80            # 层数
TOKENS = 4096          # 一个微批次的 token 数
BYTES = 2              # BF16
NVLINK = 900e9         # 第五代 NVLink 单向带宽，字节/秒
NIC = 50e9             # 400G 网卡，字节/秒
DOMAIN = int(sys.argv[1]) if len(sys.argv) > 1 else 8   # NVLink 域大小：8（普通服务器）或 72（NVL72）

act = TOKENS * HIDDEN * BYTES                  # 一次 AllReduce 的数据量
print(f"每次 AllReduce 的激活数据：{act / 1e6:.0f} MB；NVLink 域大小：{DOMAIN} 张 GPU\n")
print(f"{'TP 大小':>8} {'走哪条路':>10} {'每卡发送':>10} {'通信时间':>10}")
for tp in (2, 4, 8, 16, 32, 64):
    per_layer = 4 * 2 * (tp - 1) / tp * act    # 前向 2 次 + 反向 2 次 AllReduce，Ring 算法
    total = per_layer * LAYERS
    inside = tp <= DOMAIN
    bw = NVLINK if inside else NIC             # 跨出域时，最慢的一段决定速度
    print(f"{tp:>8} {'NVLink' if inside else '网卡':>10} {total / 1e9:>10.1f} GB {total / bw * 1000:>8.0f} ms")
```

分别运行 `python3 tp_cost.py 8`（普通 8 卡服务器）和 `python3 tp_cost.py 72`（NVL72 机柜）。我跑出的一个微批次的数字：TP = 8 在 NVLink 上约 42 ms；TP = 16 在 8 卡服务器上被迫走网卡，约 805 ms；在 NVL72 上仍走 NVLink，约 45 ms。这是忽略计算重叠等优化的粗算，只看量级。

自己改参数试试：把 NIC 改成 100e9（800G 网卡），跨机 TP 是否就可以接受了？把 TOKENS 翻倍，哪一列会跟着翻倍？

**第二步：读一个连接矩阵**。下面是一台 4 卡服务器的示例输出（为教学简化，并非某台真实机器）：

```
        GPU0  GPU1  GPU2  GPU3  NIC0  NIC1
GPU0     X    NV4   NV4   NV4   PIX   SYS
GPU1    NV4    X    NV4   NV4   PXB   SYS
GPU2    NV4   NV4    X    NV4   SYS   PIX
GPU3    NV4   NV4   NV4    X    SYS   PXB
```

**进阶（可选，需要多 GPU 云服务器）**：租一台 8 卡机器，运行：

```bash
nvidia-smi topo -m          # 连接矩阵
nvidia-smi nvlink --status  # 每条 NVLink 的状态和速率
```

再用第 8 讲的 nccl-tests 分别测「单机 8 卡」和「两机各 8 卡」的 AllReduce busbw，对比机内和机间的差距。

**完成标准**

- [ ] 用脚本结果说明：为什么 TP 的大小通常不超过 NVLink 域的大小
- [ ] 算出 800G 网卡下跨机 TP = 16 的通信时间，判断它是否足以改变结论
- [ ] 指出示例矩阵里 NIC0 应优先给哪张 GPU 用、NIC1 给哪张，理由是什么
- [ ] 算出：第五代 NVLink 的单向带宽是 400G 网卡的多少倍

### 自测题

1. 一个张量并行度为 16 的训练任务，跑在每台 8 卡的普通服务器上，会遇到什么问题？
2. 厂商说「NVLink 是 PCIe Gen5 的 14 倍」，对比的是双向还是单向？会影响结论吗？
3. 为什么 GPU 到另一个 CPU 插槽下的网卡（SYS）会变慢？

**参考答案**

1. 16 张卡跨了两台机器，张量并行的高频通信被迫走网卡，带宽降到约 1/18，训练会明显变慢。
2. 两边都是双向（1.8 TB/s 对约 128 GB/s），口径一致就不影响倍数；但和网卡比时要注意网卡常报单向。
3. 数据要经过 CPU 之间的互联，路径长、带宽受限，而且可能无法做 GPUDirect RDMA。

**示例矩阵答案**：NIC0 给 GPU0（PIX，同一 PCIe 交换芯片），NIC1 给 GPU2；单向带宽倍数 900 ÷ 50 = 18 倍。

来源：[NVIDIA NVLink 产品页](https://www.nvidia.com/es-la/data-center/nvlink/)、[GB200 NVL72 产品页](https://www.nvidia.com/en-us/data-center/gb200-nvl72)

---

[← 第 10 讲](lecture-10.md) · [第三部分：AI 集群网络（重点）](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l11/) · [第 12 讲 →](lecture-12.md)
