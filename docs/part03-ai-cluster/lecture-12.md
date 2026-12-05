# 第 12 讲：Ultra Ethernet、光互联与 CPO

**实践目标：用脚本模拟「回退 N 帧」和「选择性重传」在不同丢包率下的效率，亲眼看到 Ultra Ethernet 为什么敢不依赖无损网络；再算出一个集群换用 CPO 能省多少电。**

**核心问题：下一代 AI 网络在解决什么问题？** 两个：传输协议怎么在超大规模下既快又稳，以及把数据变成光信号这一步太耗电。

### 核心概念

**Ultra Ethernet（UEC）**：由 AMD、Arista、Broadcom、Cisco、HPE、Intel、Meta、Microsoft 等公司发起的联盟，目标是重新设计一套面向 AI 和高性能计算的以太网通信栈。规范 1.0 于 2025 年 6 月 11 日公开发布，截至本文的最新公开版本是 2026 年 7 月的 1.0.3。它的核心是一个新的传输协议 UET，主要面向第 7 讲说的后端计算网络。

| UEC 的设计 | 解决的是哪个老问题 |
| --- | --- |
| 原生支持按包喷洒，用上所有路径 | 待你填 |
| 接收端能处理乱序到达 | 待你填 |
| 不依赖全网无损，丢包后选择性重传 | 待你填 |
| 为 AI 设计的拥塞控制 | 待你填 |
| 保留 RDMA 式的硬件卸载和零拷贝 | 待你填 |

**光互联的问题**：交换机芯片发出的是电信号，要在电路板上走十几到三十厘米，到前面板的可插拔光模块里才变成光。速率越高，这段电路径的损耗越大，就要用更耗电的芯片去补偿。NVIDIA 的高管称，可插拔光模块的耗电可以达到 AI 数据中心 GPU 算力耗电的十分之一。

**CPO（共封装光学）**：把光引擎直接放在交换芯片旁边、封装在一起，电路径从厘米级缩到毫米级。按 NVIDIA 的数据，一条 1.6T 链路的功耗可以从约 30W 降到约 9W。代价是维修更难（坏了不能单独换模块），产业配套和标准还不成熟。NVIDIA 的 InfiniBand 和以太网 CPO 交换机计划在 2026 年内上市。

### 类比：把码头搬到工厂门口

原来货物要先用卡车拉一段路到码头（可插拔光模块）才上船；CPO 把码头直接建在工厂门口，省掉了耗油的卡车那段，但码头和工厂绑在一起，修起来也更麻烦。

### 和 AI 的关系

- AI 数据中心的上限越来越多取决于电力，网络省下的每一瓦都能拿去多跑 GPU
- 传输协议上，InfiniBand、RoCE 和 UEC 会在一段时间内并存；学懂前面 11 讲，任何新方案你都可以问：它换掉了哪一层，解决了哪一讲的问题

### 动手实践

**第一步（主实验，只需要 Python）：两种重传方式对决**。存为 `retransmit.py`。

```python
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
```

我跑出的结果：

| 丢包率 | 选择性重传 | 回退 N，窗口 64 | 回退 N，窗口 512 |
| --- | --- | --- | --- |
| 0.01% | 100% | 100% | 99% |
| 0.1% | 100% | 97% | 78% |
| 1% | 99% | 73% | 19% |
| 5% | 95% | 29% | 4% |

「窗口」是一次在路上的包数，链路越快、距离越远窗口就越大。这张表说明：网络越快，回退 N 帧对丢包越敏感，所以 RoCE 只能靠 PFC 把丢包压到接近零；而选择性重传在 1% 丢包下仍有 99% 效率，这就是 UEC 敢接受偶发丢包、放弃全网无损的底气。

再做一件事：把第 6 讲的 `ecmp.py` 和这个脚本合起来想——按包喷洒会产生乱序，如果接收端把乱序误当成丢包并触发回退 N 帧，会发生什么？

**第二步：填完上面的 UEC 对照表**，写出每项对应的讲次和问题。

**第三步：算电费**。用第 5 讲的例题（为简化，假设每条链路两端都用光互联）：

| 项目 | 可插拔光模块 | CPO |
| --- | --- | --- |
| 链路数 | 2048 | 2048 |
| 每条链路功耗 | 30 W | 9 W |
| 光互联总功耗 |  |  |
| 每年耗电（千瓦时） |  |  |
| 省下的电够多少张 GPU 用（按每张 1 kW 粗算） | — |  |

**第四步（可选）**：在 [UEC 规范页面](https://ultraethernet.org/specification) 下载最新规范，只读开头的概述章节，对照你填的表。

**完成标准**

- [ ] 用模拟结果解释：为什么链路越快，回退 N 帧越脆弱
- [ ] 回答乱序加回退 N 帧的问题，并说明为什么喷洒必须和「能处理乱序」配套
- [ ] 对照表每一行都能指到具体讲次
- [ ] 算出省电数字，并用一句话说出 CPO 最大的顾虑

### 自测题

1. UEC 和 RoCE 对「丢包」的态度有什么根本不同？
2. 为什么速率越高，CPO 的优势越明显？
3. 如果有人向你推销一种「全新 AI 网络技术」，你会先问哪三个问题？

**参考答案**

1. RoCE 要求网络尽量无损，靠 PFC 兜底；UEC 接受偶发丢包，靠更聪明的重传和拥塞控制来处理。
2. 电信号频率越高，同样距离的损耗越大，补偿的功耗越高，缩短电路径的收益就越大。
3. 参考：它换掉了哪一层？解决的是带宽、尾延迟、负载均衡还是功耗？代价和对生态的依赖是什么？

**电费表答案**：可插拔 61.44 kW，约 53.8 万千瓦时/年；CPO 18.43 kW，约 16.1 万千瓦时/年；省下约 43 kW，够约 43 张 GPU 用。

**UEC 对照表答案**：按包喷洒 → 第 6 讲哈希碰撞；处理乱序 → 第 6 讲喷洒的代价；不依赖无损 → 第 10 讲 PFC 的风险；AI 拥塞控制 → 第 3 讲和第 10 讲的 incast；硬件卸载 → 第 9 讲 RDMA。

来源：[UEC 1.0 发布公告](https://www.linuxfoundation.org/press/uec-launches-spec-1.0)、[UEC 规范版本页](https://ultraethernet.org/specification)、[NVIDIA CPO 技术博客](https://developer.nvidia.com/blog/scaling-ai-factories-with-co-packaged-optics-for-better-power-efficiency)、[IEEE Spectrum 关于 CPO 的报道](https://spectrum.ieee.org/co-packaged-optics)、[NVIDIA 硅光产品页](https://nvidia.com/en-us/networking/products/silicon-photonics)

---

[← 第 11 讲](lecture-11.md) · [第三部分：AI 集群网络（重点）](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l12/) · [第 13 讲 →](../part04-inference-apps/lecture-13.md)
