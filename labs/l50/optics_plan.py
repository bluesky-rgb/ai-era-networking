# 光链路预算 + AI 集群网络的物料估算
# 用法：python3 optics_plan.py [GPU 数量] [交换机端口数]      默认 1024 张卡、64 口 400G 交换机
import math, sys

# ---- 1. 光功率预算：这条光纤能不能通？ ----
# 预算 = 标准允许的「最大信道插入损耗」（IEEE 802.3 规定的值；具体以模块手册为准）
# 损耗 = 光纤长度 × 每公里衰减 + 每个活动连接器（跳线插头、配线架）损耗 + 每个熔接点损耗
CONNECTOR_DB, SPLICE_DB = 0.5, 0.1
FIBER = {"多模 OM4 @850nm": 3.0, "单模 @1310nm": 0.4}                 # dB/km，按标准里的最坏值算
LINKS = [  # 名称, 模块类型, 允许插损 dB, 光纤类型, 长度 m, 连接器数, 熔接点数
    ("同一机柜列内，直连",                 "100G-SR4", 1.9, "多模 OM4 @850nm", 60, 2, 0),
    ("跨机房，经两次配线架",               "100G-SR4", 1.9, "多模 OM4 @850nm", 80, 4, 0),
    ("leaf 到 spine，经两次配线架",        "400G-DR4", 3.0, "单模 @1310nm", 450, 4, 0),
    ("园区两栋楼之间",                     "400G-FR4", 4.0, "单模 @1310nm", 1800, 4, 2),
    ("同城两个机房",                       "100G-LR4", 6.3, "单模 @1310nm", 10000, 2, 6),
]
print("光链路预算（损耗 ≤ 允许值才能保证误码率达标）")
for name, mod, budget, fiber, m, conn, splice in LINKS:
    loss = m / 1000 * FIBER[fiber] + conn * CONNECTOR_DB + splice * SPLICE_DB
    ok = "通过" if loss <= budget else "超标"
    print(f"  {name:22} {mod:9} {m:>6} m  光纤 {m / 1000 * FIBER[fiber]:4.2f} + 接头 {conn * CONNECTOR_DB:3.1f}"
          f" + 熔接 {splice * SPLICE_DB:3.1f} = {loss:4.2f} dB / 允许 {budget} dB → {ok}（余量 {budget - loss:+.2f}）")

# ---- 2. 一个两层 Spine-Leaf GPU 网络要多少交换机、多少条线、多少个光模块？ ----
gpus = int(sys.argv[1]) if len(sys.argv) > 1 else 1024
radix = int(sys.argv[2]) if len(sys.argv) > 2 else 64                  # 每台交换机的 400G 端口数（64 口 = 25.6T 芯片；51.2T 芯片可做 128 口 400G）
down = radix // 2                                                       # 无阻塞：一半端口朝下接网卡，一半朝上接 spine
leaves = math.ceil(gpus / down)
spines = math.ceil(leaves * down / radix)
max_two_tier = radix * radix // 2
print(f"\n{gpus} 张 GPU、每卡一块 400G 网卡、交换机 {radix} 口（无阻塞，收敛比 1:1）")
if gpus > max_two_tier:
    print(f"  超过两层网络的上限 {max_two_tier} 个端点（= 端口数² / 2），需要三层网络或更大的交换机")
else:
    nic_links, fabric_links = gpus, leaves * down
    print(f"  leaf 交换机 {leaves} 台，spine 交换机 {spines} 台；两层上限 {max_two_tier} 个端点")
    print(f"  网卡 → leaf 的线 {nic_links} 条，leaf → spine 的线 {fabric_links} 条")
    print(f"  如果全部用光模块：{2 * (nic_links + fabric_links)} 个（每条线两头各一个）")
    print(f"  如果网卡到 leaf 能用 3 米内的铜缆（DAC）：光模块减少到 {2 * fabric_links} 个")
    print(f"  按每个 400G 光模块约 10 W 估算，光模块功耗约 {2 * (nic_links + fabric_links) * 10 / 1000:.1f} kW")
