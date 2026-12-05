# 第 51 讲：网卡、PCIe 与服务器内部

**实践目标：算清楚 PCIe 插槽会不会卡住网卡（为什么 400G 网卡插在 Gen4 插槽上只能跑到一半多），并在自己的机器上查出每块网卡的驱动、PCIe 链路和它挂在哪个 NUMA 节点上；理解 AI 服务器里 GPU、网卡、PCIe 交换芯片的摆放为什么至关重要。**

**核心问题：网卡标着 400G，交换机也是 400G，为什么实测只有 200 多 G？** 包在进入网线之前，还要在服务器内部走一段路——这段路上的任何一个环节都可能比网线还窄。

### 使用场景

- **GPU 服务器选型与验收**：8 卡服务器通常配 8 块 400G 网卡，每块网卡和每张 GPU 怎么接到 CPU 或 PCIe 交换芯片上，决定了 GPUDirect RDMA（第 9 讲）能不能跑满
- **性能排障**：网卡被插进了只有 x8 带宽的插槽、或者 PCIe 协商成了低一代速率、或者程序跑在离网卡较远的那颗 CPU 上，都会让吞吐「莫名其妙」掉一截
- **虚拟化和云**：一块物理网卡切成几十个虚拟网卡直通给虚拟机（SR-IOV），或者由 DPU 承担整个虚拟网络

### 交互流程

**发送一个包时，服务器内部发生了什么**

1. 应用把数据交给内核（或者 RDMA 应用直接交给网卡，第 9 讲），驱动在内存里准备好**描述符**：一小段记录，写明「数据在内存哪个地址、多长、要做哪些卸载」
2. 驱动写网卡的一个寄存器（叫「门铃」），通知网卡有新活了——这一步通过 PCIe 完成
3. 网卡通过 **DMA** 主动去内存里把描述符和数据读过来，全程不需要 CPU 逐字节搬运
4. 网卡的 MAC 部分加上以太网帧头尾、算校验和，PHY / SerDes 把它变成线路上的信号（第 49 讲），送进光模块或铜缆
5. 发送完成后，网卡往内存里写一条「完成记录」，必要时发一个中断

接收方向反过来：网卡把收到的帧 DMA 进内存里预先准备好的缓冲区（第 45 讲的接收环），再通知 CPU。

**PCIe 本身也是一张网络**：它有分层（事务层、数据链路层、物理层）、有包（TLP）、有流量控制和重传、有交换芯片（PCIe Switch）。数据要按「包」传、带包头，所以有效带宽总是低于标称速率。

### 关键机制

**PCIe 各代带宽**

| 代 | 每通道速率 | 编码 | x16 单向可用（约） | 能喂饱的网卡 |
| --- | --- | --- | --- | --- |
| Gen3 | 8 GT/s | 128b/130b | 约 110 Gb/s | 100G |
| Gen4 | 16 GT/s | 128b/130b | 约 230 Gb/s | 200G |
| Gen5 | 32 GT/s | 128b/130b | 约 460 Gb/s | 400G |
| Gen6 | 64 GT/s（PAM4） | FLIT 定长包 | 约 880 Gb/s | 800G |

- **NUMA：内存和设备都有「远近」**。双路服务器有两颗 CPU，每颗有自己的内存和自己的 PCIe 通道。网卡插在 CPU0 下面，而程序跑在 CPU1 上，数据就要跨一次 CPU 间的互联，带宽降低、延迟增加。规则是：**处理网络流量的线程、它用的内存、网卡，三者放在同一个 NUMA 节点上**
- **GPU 与网卡的「亲和」**：GPUDirect RDMA 让网卡直接读写 GPU 显存，不经过 CPU 内存。最理想的是 GPU 和它对应的网卡挂在同一个 PCIe 交换芯片下面，数据只走「GPU → PCIe 交换芯片 → 网卡」这一小段；如果要绕道 CPU，带宽和延迟都会变差。`nvidia-smi topo -m` 用 PIX（同一个 PCIe 交换芯片）、PXB、PHB、NODE、SYS（跨 CPU）表示这种远近关系，PIX 最好、SYS 最差
- **SR-IOV**：一块物理网卡对外呈现为一个「物理功能」加上几十个「虚拟功能」，每个虚拟功能可以直通给一台虚拟机或一个容器，绕过宿主机的软件交换，接近物理网卡的性能
- **SmartNIC 与 DPU**：在网卡上加 FPGA 或一组 ARM 核，把虚拟交换（第 47 讲的 OVS）、加解密、存储协议、防火墙这些原本占用宿主机 CPU 的工作卸载到网卡上。云厂商用它把「租给客户的 CPU」和「运营方的基础设施」物理隔离开——宿主机上的客户代码根本碰不到网络的控制面
- **网卡的关键指标**：速率和端口数、是否支持 RDMA（RoCE / InfiniBand）、卸载能力（第 45 讲的 TSO、GRO、校验和，以及 VXLAN 封装卸载）、队列数（决定 RSS 能分给多少个 CPU）、PCIe 代数和通道数、功耗

### 动手实践

**PCIe 带宽计算 + 查看本机网卡**。存为 `pcie_nic.py`：

```python
# PCIe 会不会成为网卡的瓶颈？再看看本机每块网卡挂在哪、离哪个 CPU 近
# 用法：python3 pcie_nic.py
import glob, os

# ---- 1. PCIe 各代每条通道（lane）的速率 ----
GENS = {  # 代: (每通道 GT/s, 编码效率)
    "Gen3": (8, 128 / 130), "Gen4": (16, 128 / 130), "Gen5": (32, 128 / 130), "Gen6": (64, 242 / 256)}
TLP_EFF = 256 / (256 + 26)            # 每个 256 字节的数据包还要带约 26 字节的包头、校验和帧开销
def usable_gbps(gen, lanes):
    gt, enc = GENS[gen]
    return gt * enc * lanes * TLP_EFF     # 单向可用带宽，Gb/s

print("PCIe 插槽单向可用带宽（已扣除编码和包头开销，实际还会再低一些）")
for gen in GENS:
    print(f"  {gen}  x8 {usable_gbps(gen, 8):6.0f} Gb/s    x16 {usable_gbps(gen, 16):6.0f} Gb/s")

print("\n网卡和插槽搭配：")
for nic, gen, lanes in ((100, "Gen3", 16), (200, "Gen4", 16), (400, "Gen4", 16), (400, "Gen5", 16),
                        (800, "Gen5", 16), (800, "Gen6", 16)):
    cap = usable_gbps(gen, lanes)
    verdict = "够用" if cap >= nic else f"瓶颈：网卡只能跑到约 {cap / nic:.0%}"
    print(f"  {nic:>3}G 网卡 插在 {gen} x{lanes}（{cap:4.0f} Gb/s）→ {verdict}")

# ---- 2. 本机的网卡：速率、驱动、PCIe 链路、NUMA 节点 ----
def rd(path, default="-"):
    try:
        return open(path).read().strip()
    except OSError:
        return default
print("\n本机网卡：")
for dev in sorted(glob.glob("/sys/class/net/*")):
    name = os.path.basename(dev)
    pci = os.path.realpath(dev + "/device") if os.path.exists(dev + "/device") else None
    drv = os.path.basename(os.path.realpath(dev + "/device/driver")) if pci else "虚拟设备（没有对应的硬件）"
    line = f"  {name:10} 速率 {rd(dev + '/speed')} Mb/s  MTU {rd(dev + '/mtu')}  驱动 {drv}"
    if pci and os.path.exists(pci + "/current_link_speed"):
        line += (f"  PCIe {rd(pci + '/current_link_speed')} x{rd(pci + '/current_link_width')}"
                 f"（最高 {rd(pci + '/max_link_speed')} x{rd(pci + '/max_link_width')}）"
                 f"  NUMA 节点 {rd(pci + '/numa_node')}")
    print(line)
nodes = glob.glob("/sys/devices/system/node/node*")
print(f"\n本机 NUMA 节点 {len(nodes)} 个：" + "；".join(
    f"{os.path.basename(n)} 的 CPU {rd(n + '/cpulist')}" for n in sorted(nodes)))
```

我在本机（一台云上的虚拟机）实测的输出：

```text
PCIe 插槽单向可用带宽（已扣除编码和包头开销，实际还会再低一些）
  Gen3  x8     57 Gb/s    x16    114 Gb/s
  Gen4  x8    114 Gb/s    x16    229 Gb/s
  Gen5  x8    229 Gb/s    x16    458 Gb/s
  Gen6  x8    439 Gb/s    x16    879 Gb/s

网卡和插槽搭配：
  100G 网卡 插在 Gen3 x16（ 114 Gb/s）→ 够用
  200G 网卡 插在 Gen4 x16（ 229 Gb/s）→ 够用
  400G 网卡 插在 Gen4 x16（ 229 Gb/s）→ 瓶颈：网卡只能跑到约 57%
  400G 网卡 插在 Gen5 x16（ 458 Gb/s）→ 够用
  800G 网卡 插在 Gen5 x16（ 458 Gb/s）→ 瓶颈：网卡只能跑到约 57%
  800G 网卡 插在 Gen6 x16（ 879 Gb/s）→ 够用

本机网卡：
  eth0       速率 -1 Mb/s  MTU 1400  驱动 virtio_net
  ifb0       速率 - Mb/s  MTU 1500  驱动 虚拟设备（没有对应的硬件）
  lo         速率 - Mb/s  MTU 65536  驱动 虚拟设备（没有对应的硬件）

本机 NUMA 节点 1 个：node0 的 CPU 0-1
```

读法：

- 每一代网卡几乎都要求「新一代 PCIe」才能跑满：400G 配 Gen5、800G 配 Gen6。这就是为什么 AI 服务器的网卡升级总是和 CPU、主板换代绑在一起
- 我这台机器是虚拟机，网卡是半虚拟化的 `virtio_net`：速率显示 -1（没有物理速率的概念），也看不到 PCIe 链路信息，MTU 是云平台设的 1400。在一台物理服务器上运行，会看到类似「PCIe 16.0 GT/s PCIe x16（最高 16.0 GT/s PCIe x16）NUMA 节点 1」的信息——**当前值低于最高值**，就说明插槽或协商有问题

**在物理服务器上继续检查**（未在本机实测）：

```bash
lspci | grep -i ethernet                                  # 找到网卡的 PCIe 地址，例如 41:00.0
sudo lspci -s 41:00.0 -vv | grep -E "LnkCap|LnkSta"      # 能力（LnkCap）和实际协商结果（LnkSta）
cat /sys/class/net/eth0/device/numa_node                 # 网卡在哪个 NUMA 节点
numactl --cpunodebind=1 --membind=1 iperf3 -s            # 把程序和内存绑到网卡所在的节点上
nvidia-smi topo -m                                        # GPU 与网卡之间的拓扑（有 NVIDIA GPU 时）
```

**完成标准**

- [ ] 能说出一个包从应用到网线、经过服务器内部的 5 个步骤
- [ ] 用脚本解释为什么 400G 网卡需要 PCIe Gen5
- [ ] 能读懂 `nvidia-smi topo -m` 里 PIX 和 SYS 的区别，并说明对 GPUDirect RDMA 的影响

### 自测题

1. 一台双路服务器，网卡插在 CPU0 的插槽上，推理服务的进程却被调度到了 CPU1，会有什么影响？怎么修？
2. 云厂商为什么愿意在每台服务器上多花钱装一块 DPU？
3. `lspci -vv` 显示某块网卡 LnkCap 是 16GT/s x16，LnkSta 是 8GT/s x8，可能是什么原因？

**参考答案**

1. 每个包都要跨 CPU 间互联传输，带宽下降、延迟和抖动增加，CPU0 的内存控制器还会被额外占用。用 `numactl` 或服务的 CPU 亲和性设置，把进程和内存绑到网卡所在的 NUMA 节点；网卡中断也要分到同一节点的 CPU 上。
2. 把虚拟网络、存储、安全这些「基础设施工作」从主机 CPU 上搬走，主机 CPU 可以全部卖给客户；同时让基础设施的控制面和客户的代码在物理上隔离，更安全。
3. 插槽本身只接了 8 条通道（物理上是 x16 槽，电气上只有 x8）、经过了一个低速的 PCIe 交换芯片或转接卡、BIOS 里限制了速率，或者信号质量不好导致降速协商。先查主板手册里这个插槽的规格，再看 BIOS 设置，最后换插槽排除硬件问题。

---

[← 第 50 讲](lecture-50.md) · [第十部分：硬件、物理基础设施与互联网结构](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l51/) · [第 52 讲 →](lecture-52.md)
