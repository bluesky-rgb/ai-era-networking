# 机柜规划：一个机柜能放几台 GPU 服务器？受空间、供电、散热哪个先卡住？
# 用法：python3 rack_plan.py          （数值为示意，实际以设备手册和机房条件为准）
import math

RACK_U = 42                                  # 标准机柜高度（U，1U = 44.45 mm）
RESERVED_U = 4                               # 留给交换机、配线架、理线器
SERVERS = {  # 名称: (高度 U, 满载功耗 kW)
    "通用 2U 服务器":           (2, 0.8),
    "8 卡 GPU 服务器（风冷）":  (8, 10.2),
    "8 卡 GPU 服务器（新一代）": (10, 14.3),
}
RACKS = {  # 机柜类型: (每路供电上限 kW, 散热方式)
    "传统机房机柜":   (12, "风冷"),
    "高密度风冷机柜": (40, "风冷 + 冷热通道封闭"),
    "液冷机柜":       (130, "冷板 / 浸没液冷"),
}
for rack, (kw, cooling) in RACKS.items():
    print(f"\n{rack}（每路供电 {kw} kW，{cooling}）")
    for name, (u, p) in SERVERS.items():
        by_space = (RACK_U - RESERVED_U) // u
        by_power = math.floor(kw / p)          # A、B 两路供电互为备份：任意一路断电，另一路要能独自扛下全部负载
        n = min(by_space, by_power)
        limit = "空间" if by_space <= by_power else "供电"
        heat = n * p
        if n == 0:
            print(f"  {name:16} 一台都放不下：单台 {p} kW 已超过每路供电上限"); continue
        print(f"  {name:16} 放 {n:2} 台（先被{limit}卡住），总功耗 {heat:5.1f} kW，"
              f"散热需带走约 {heat * 3412:7.0f} BTU/h")

# 一个 1024 卡集群的机房级估算
gpu_servers, per_rack = 128, 4
print(f"\n1024 张卡 = {gpu_servers} 台 8 卡服务器，每柜 {per_rack} 台 → {gpu_servers // per_rack} 个计算机柜")
it_kw = gpu_servers * 10.2 + 48 * 1.5        # 服务器 + 约 48 台交换机（按每台 1.5 kW）
for pue in (1.5, 1.2):
    print(f"  IT 负载约 {it_kw / 1000:.2f} MW；PUE {pue} 时整个机房约 {it_kw * pue / 1000:.2f} MW"
          f"（多出来的 {it_kw * (pue - 1) / 1000:.2f} MW 主要是制冷）")
