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
