# 第 9 讲：RDMA 原理

**实践目标：不用任何特殊硬件，在 Linux 虚拟机里用 Soft-RoCE 创建一块「软件 RDMA 网卡」，跑通一次 RDMA 传输，并能说出 QP、CQ、MR 各是什么。**

**核心问题：为什么要绕开 CPU 传数据？** 因为在 100G 以上的速度下，内核协议栈的拷贝、中断和上下文切换会成为瓶颈，而且带来不稳定的延迟。

### 核心概念

|  | 传统 TCP | RDMA |
| --- | --- | --- |
| 数据拷贝 | 应用内存 ↔ 内核缓冲 ↔ 网卡，至少一次拷贝 | 零拷贝，网卡直接读写应用内存 |
| 协议处理 | 操作系统内核（CPU） | 网卡硬件（协议卸载） |
| 系统调用 | 每次收发都要进内核 | 建好连接后绕过内核（内核旁路） |
| 对端 CPU | 必须参与接收 | 单边操作（RDMA Write/Read）时对端 CPU 完全不参与 |
| 典型延迟 | 数十微秒 | 几微秒 |

**三个必须认识的对象（Verbs 编程接口）**：

- **MR（内存注册）**：先把一块内存「登记」给网卡，锁定在物理内存里，并拿到一把「钥匙」；对端拿着地址和钥匙才能直接读写
- **QP（队列对）**：一对发送队列 + 接收队列，相当于 RDMA 里的「连接」。应用把任务（如「把这块内存写到对方那个地址」）丢进队列，网卡自己去做
- **CQ（完成队列）**：网卡做完一件事，往这里放一条「完成通知」，应用轮询它

**GPUDirect RDMA**：网卡直接读写 GPU 显存，连 CPU 内存都不经过。这是 AI 集群跨机通信的标配。

### 类比：前台转交 vs 仓库钥匙

TCP 像把包裹交给对方公司前台，前台签收、登记、再转交到各部门。RDMA 像对方提前给了你仓库某个货架的钥匙（MR），你的司机（网卡）直接把货放上去，对方员工（CPU）不用停下手上的工作。

### 和 AI 的关系

- NCCL 跨机通信默认走 RDMA（InfiniBand 或 RoCE）+ GPUDirect，CPU 留给数据加载等工作
- AI 服务器常见「每张 GPU 配一张 RDMA 网卡」的 1:1 配比，并把网卡和 GPU 放在同一个 PCIe 交换芯片下，缩短路径
- RDMA 要求网络尽量不丢包，这是第 10 讲的主题

### 动手实践

在 Ubuntu 虚拟机里执行。Soft-RoCE（rxe）用内核软件模拟 RoCE 网卡，只用来学习接口和流程，不代表真实性能。

```bash
# 1. 安装 RDMA 用户态工具
sudo apt install -y rdma-core ibverbs-utils perftest rdmacm-utils

# 2. 加载 Soft-RoCE，并绑定到你的网卡（先用 ip link 查网卡名，下面以 eth0 为例）
sudo modprobe rdma_rxe
sudo rdma link add rxe0 type rxe netdev eth0
rdma link show

# 3. 看看这块「RDMA 网卡」
ibv_devices
ibv_devinfo -d rxe0

# 4. 跑一次 RDMA 发送带宽测试
#    终端 A（服务端）
ib_send_bw -d rxe0
#    终端 B（客户端），填 eth0 的 IP；若报 GID 相关错误，两端都加 -x 1 再试
ib_send_bw -d rxe0 <eth0 的 IP>

# 5. 用 rping 看连接建立和数据往返的过程
rping -s -a <eth0 的 IP> -v              # 终端 A
rping -c -a <eth0 的 IP> -v -C 3         # 终端 B
```

有两台虚拟机的话，把服务端和客户端分开在两台上更接近真实场景，还可以用 Wireshark 抓到 RoCEv2 的包（UDP 端口 4791）。

**完成标准**

- [ ] `ibv_devices` 里看到 rxe0
- [ ] `ib_send_bw` 或 `rping` 成功跑完
- [ ] 在 `ibv_devinfo` 输出里找到 transport 字段，解释它为什么是 InfiniBand 却跑在以太网上（为第 10 讲留个问号）

### 自测题

1. RDMA 的“零拷贝”和“内核旁路”分别省掉了什么？
2. 为什么 RDMA 必须先做内存注册？
3. Soft-RoCE 能不能提升性能？为什么？

**参考答案**

1. 零拷贝省掉了内存之间的搬运；内核旁路省掉了每次收发的系统调用和上下文切换。
2. 网卡要直接访问这块内存，必须确保它不会被操作系统换出或移动，并用钥匙控制谁能访问。
3. 不能。协议仍由 CPU 上的内核软件处理，只有真正的 RDMA 网卡才把工作卸载到硬件。

---

[← 第 8 讲](lecture-08.md) · [第三部分：AI 集群网络（重点）](README.md) · [返回目录](../../README.md) · [第 10 讲 →](lecture-10.md)
