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
