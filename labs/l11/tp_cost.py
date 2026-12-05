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
