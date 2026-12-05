# 毕业项目计算器：把整个系列里的估算串起来，给一个 AI 集群生成「网络设计说明」的数字底稿
# 用法：python3 capstone_calc.py [--gpus 2048] [--nic 400] [--radix 128] [--pcie Gen5]
#                                [--rack-kw 40] [--server-kw 10.2] [--model-gb 14] [--dp 256]
# 输出：屏幕打印，并写入 design_brief.md。所有数字都是粗略估算，用来检查方案的量级是否合理。
import argparse, math

p = argparse.ArgumentParser()
p.add_argument("--gpus", type=int, default=2048)        # GPU 总数
p.add_argument("--per-server", type=int, default=8)     # 每台服务器几张卡
p.add_argument("--nic", type=int, default=400)          # 每张卡配一块多少 G 的网卡（后端网络）
p.add_argument("--radix", type=int, default=128)        # 交换机有多少个该速率的端口（51.2T 芯片 = 128×400G）
p.add_argument("--pcie", default="Gen5")
p.add_argument("--rack-kw", type=float, default=40)     # 每个机柜每路供电上限
p.add_argument("--server-kw", type=float, default=10.2) # 每台 GPU 服务器满载功耗
p.add_argument("--model-gb", type=float, default=14)    # 每步要同步的梯度大小（如 7B 参数 × 2 字节）
p.add_argument("--dp", type=int, default=256)           # 数据并行的组数（参与跨机 AllReduce 的成员数）
p.add_argument("--optic-w", type=float, default=10)     # 每个光模块功耗
a = p.parse_args()
out = []
def say(s=""): print(s); out.append(s)

say(f"# {a.gpus} 卡 AI 集群网络设计底稿\n")
servers = math.ceil(a.gpus / a.per_server)

# ---- 1. 后端网络规模（第 5、50 讲）----
down = a.radix // 2
two_tier_max = a.radix * a.radix // 2
say("## 1. 后端计算网络（第 5、6、50 讲）")
if a.gpus <= two_tier_max:
    leaves = math.ceil(a.gpus / down); spines = math.ceil(leaves * down / a.radix)
    links = a.gpus + leaves * down
    say(f"- 两层 Spine-Leaf、收敛比 1:1：leaf {leaves} 台，spine {spines} 台（两层上限 {two_tier_max} 个端点）")
else:
    pods = math.ceil(a.gpus / (a.radix * a.radix // 4))      # 三层胖树：每个 pod 含 radix/2 台 leaf × 每台 radix/2 个端点
    leaves = math.ceil(a.gpus / down); spines = leaves; supers = math.ceil(leaves * down / a.radix)
    links = a.gpus + 2 * leaves * down
    say(f"- 超出两层上限 {two_tier_max}，需要三层：约 {pods} 个 pod，leaf {leaves} 台、spine {spines} 台、超级 spine 约 {supers} 台")
say(f"- 轨道优化：每台服务器 {a.per_server} 块网卡分别接 {a.per_server} 个「轨道」，同号 GPU 之间只经过一跳 leaf")
optics = 2 * links; optics_kw = optics * a.optic_w / 1000
say(f"- 线缆 {links} 条；全部用光模块需 {optics} 个，约 {optics_kw:.1f} kW；网卡到 leaf 改用铜缆可省 {2 * a.gpus} 个")

# ---- 2. 服务器内部（第 51 讲）----
gt = {"Gen4": 16, "Gen5": 32, "Gen6": 64}[a.pcie]
pcie = gt * (128 / 130 if a.pcie != "Gen6" else 242 / 256) * 16 * 256 / 282
say("\n## 2. 服务器内部（第 9、11、51 讲）")
say(f"- {a.pcie} x16 单向可用约 {pcie:.0f} Gb/s，{a.nic}G 网卡{'可以跑满' if pcie >= a.nic else '会被 PCIe 卡住，需要升级插槽代数'}")
say(f"- 每台 {a.per_server} 卡：机内用 NVLink 等高速互联做张量并行，跨机走 RDMA；GPU 与对应网卡应挂在同一 PCIe 交换芯片下（nvidia-smi topo 显示 PIX）")

# ---- 3. 通信时间（第 8 讲）----
bw = a.nic / 8                                             # GB/s
t_ar = 2 * (a.dp - 1) / a.dp * a.model_gb / bw
say("\n## 3. 每步跨机通信（第 8 讲，环形 AllReduce 粗算，不计与计算的重叠）")
say(f"- 每个成员要收发约 2×(N−1)/N × {a.model_gb} GB，在 {a.nic}G 上约 {t_ar:.2f} 秒")
say(f"- 如果网络只跑到 60% 效率（拥塞、哈希碰撞），变成 {t_ar / 0.6:.2f} 秒——这就是第 6、10、12 讲在解决的问题")

# ---- 4. 机房（第 53 讲）----
per_rack = max(1, int(a.rack_kw // a.server_kw))
racks = math.ceil(servers / per_rack)
switches = leaves + spines + (supers if a.gpus > two_tier_max else 0)
it_kw = servers * a.server_kw + switches * 1.5 + optics_kw
say("\n## 4. 机房（第 50、53 讲）")
say(f"- {servers} 台服务器，每柜（每路 {a.rack_kw:g} kW）放 {per_rack} 台 → {racks} 个计算机柜，另需网络柜")
say(f"- IT 负载约 {it_kw / 1000:.2f} MW，PUE 1.3 时机房约 {it_kw * 1.3 / 1000:.2f} MW；其中网络（交换机 + 光模块）约占 {(switches * 1.5 + optics_kw) / it_kw:.1%}")
if per_rack * a.per_server < 32:
    say(f"- 每柜只有 {per_rack * a.per_server} 张卡，服务器到 leaf 多半跨机柜，铜缆难以覆盖 → 考虑液冷高密度机柜")

# ---- 5. 可靠性（第 49、54 讲）----
say("\n## 5. 可靠性（第 49、50、54 讲）")
say(f"- {optics} 个光模块，若每个平均 100 万小时出一次故障（示意值），全集群约每 {1 / (optics / 1_000_000 * 24):.1f} 天坏一个")
say("- 训练任务对单链路故障很敏感：用 BFD 或链路层快速检测 + 检查点恢复；持续监控 pre-FEC BER 和光功率，提前更换")
say("- 推理前端：VRRP / Anycast 多入口、多可用区；出口双线 + BFD")

open("design_brief.md", "w").write("\n".join(out) + "\n")
print("\n（已写入 design_brief.md）")
