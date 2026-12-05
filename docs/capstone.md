# 毕业项目：给一个 AI 集群写一页网络设计说明

**实践目标：把 55 讲学到的东西用在一个完整的真实场景里——为一个 2048 张 GPU、既做训练又对外提供推理服务的集群，写一份网络设计说明。先用计算器把关键数字算出来，再逐条回答 18 个设计问题，最后对照参考设计和评审标准自查。能独立写完，这个系列就真正学会了。**

### 题目设定

- 2048 张 GPU，每台服务器 8 张，每张 GPU 配一块 400G 网卡，用于训练（后端网络）
- 同一批机器白天做推理，用户来自全国各地，通过 HTTPS 调用 API，要求首字延迟尽量低
- 机房单路供电每柜 40 kW，可以改造为液冷但需要预算论证
- 研发人员分散在两个城市，需要远程访问集群；有合作方需要临时访问某几台机器
- 机房有两家运营商的互联网出口

### 第一步：用计算器算出关键数字

下面这个脚本把第 5、8、50、51、53、54 讲里的估算串在一起，输出一份 Markdown 格式的「数字底稿」。存为 `capstone_calc.py`：

```python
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
```

我在本机实测的输出（默认参数）：

```text
# 2048 卡 AI 集群网络设计底稿

## 1. 后端计算网络（第 5、6、50 讲）
- 两层 Spine-Leaf、收敛比 1:1：leaf 32 台，spine 16 台（两层上限 8192 个端点）
- 轨道优化：每台服务器 8 块网卡分别接 8 个「轨道」，同号 GPU 之间只经过一跳 leaf
- 线缆 4096 条；全部用光模块需 8192 个，约 81.9 kW；网卡到 leaf 改用铜缆可省 4096 个

## 2. 服务器内部（第 9、11、51 讲）
- Gen5 x16 单向可用约 458 Gb/s，400G 网卡可以跑满

## 3. 每步跨机通信（第 8 讲，环形 AllReduce 粗算，不计与计算的重叠）
- 每个成员要收发约 2×(N−1)/N × 14 GB，在 400G 上约 0.56 秒
- 如果网络只跑到 60% 效率（拥塞、哈希碰撞），变成 0.93 秒——这就是第 6、10、12 讲在解决的问题

## 4. 机房（第 50、53 讲）
- 256 台服务器，每柜（每路 40 kW）放 3 台 → 86 个计算机柜，另需网络柜
- IT 负载约 2.77 MW，PUE 1.3 时机房约 3.59 MW；其中网络（交换机 + 光模块）约占 5.6%
- 每柜只有 24 张卡，服务器到 leaf 多半跨机柜，铜缆难以覆盖 → 考虑液冷高密度机柜

## 5. 可靠性（第 49、50、54 讲）
- 8192 个光模块，若每个平均 100 万小时出一次故障（示意值），全集群约每 5.1 天坏一个
```

再试一下放大规模：`python3 capstone_calc.py --gpus 16384 --radix 64 --rack-kw 130`。我实测会看到：需要三层网络（约 16 个 pod、256 台超级 spine），光模块接近 10 万个、功耗约 1 MW，网络约占 IT 负载的 12%，而且平均**每天会坏两个光模块**。规模扩大 8 倍，问题的性质变了：故障从偶发事件变成日常，网络设计必须假设「随时有链路在坏」。

### 第二步：逐条回答 18 个设计问题

每题用两三句话回答，写清楚「选什么、为什么、代价是什么」，并在括号里注明依据的讲次。

**计算网络**

- [ ] 机内怎么连？每个 NVLink 域多大？哪些并行方式放在机内，哪些跨机？（第 8、11 讲）
- [ ] 后端网络用几层、多少台 leaf 和 spine、收敛比多少？要不要轨道优化？（第 5 讲，用计算器的结果）
- [ ] 用 InfiniBand、RoCE 还是 UEC？如果是 RoCE，PFC 和 ECN 怎么配，怎么防 PFC 死锁？（第 10、12、54 讲）
- [ ] 怎么应对大象流哈希碰撞？（第 6 讲）
- [ ] 每步跨机通信量和时间大约多少？网络效率降到多少时，通信会超过计算时间？（第 8 讲，计算器）

**硬件与机房**

- [ ] 网卡、PCIe 代数、GPU 与网卡的拓扑怎么选？（第 51 讲）
- [ ] 哪些链路用铜缆、哪些用光模块？光模块选哪种型号？光功率预算是否达标？（第 49、50 讲）
- [ ] 每柜放几台服务器？要不要改液冷？用计算器的数字论证（第 53 讲）
- [ ] 交换芯片的缓冲和表项容量够不够？选浅缓冲还是深缓冲？（第 52 讲）

**前端、推理与外部连接**

- [ ] 前端网络和后端网络怎么分开？租户隔离放在哪一层？（第 7、21、22 讲）
- [ ] 推理用户从哪里进来？首字延迟里网络占多少，怎么压低？用不用 HTTP/3？（第 4、13、36、37 讲）
- [ ] 两条出口线路怎么分流、怎么切换？用 BGP 还是策略路由？故障多久能发现？（第 19、20、29、54 讲）
- [ ] 用户主要在哪些运营商？要不要在 IXP 做对等、接入 CDN？（第 13、55 讲）

**安全、运维与可靠性**

- [ ] 异地员工和合作方怎么访问？用哪类 VPN，按什么身份授权？SSH 走不走跳板？（第 17、18、21、40 讲）
- [ ] 对外服务的攻击面有哪些？DDoS 怎么防？内网怎么做入侵检测？（第 43、44 讲）
- [ ] 带外管理网怎么建？主网络全挂时还能不能远程救回来？（第 53 讲）
- [ ] 配置怎么管理？变更怎么校验、分批下发和回滚？（第 47、48 讲）
- [ ] 监控哪些指标？光模块、FEC、队列丢包、BGP 会话、延迟分位数，各在什么阈值告警？（第 32、45、49 讲）

### 第三步：对照参考设计

先自己写完再看。这不是唯一正确答案，而是一个「每个决定都说得出理由」的样例。

| 决策点 | 参考选择 | 主要理由 | 讲次 |
| --- | --- | --- | --- |
| 机内互联 | 每台 8 卡 NVLink 全互联；张量并行只放在机内 | 张量并行通信最密集，必须走机内高带宽 | 8、11 |
| 后端拓扑 | 两层 Spine-Leaf，收敛比 1:1，8 条轨道；51.2T 交换机下 32 台 leaf + 16 台 spine | 2048 端点在两层上限之内；轨道优化让同号 GPU 一跳可达 | 5 |
| 传输技术 | RoCEv2 + ECN（DCQCN）为主，PFC 只作最后兜底，并开启 PFC 看门狗 | 以太网生态和运维能力复用；看门狗防 PFC 风暴和死锁 | 10、54 |
| 负载均衡 | 自适应路由或按包喷洒（需网卡支持乱序重组），备选为按流 ECMP 加多 QP | 少量大象流时按流哈希容易碰撞 | 6、12 |
| 网卡与服务器 | 每卡一块 400G 网卡，PCIe Gen5 x16，GPU 与网卡同一 PCIe 交换芯片 | 避免 PCIe 成为瓶颈，保证 GPUDirect RDMA 路径最短 | 9、51 |
| 线缆与光模块 | 机柜内铜缆；leaf 到 spine 用 400G/800G DR 单模光模块；新建布线全部单模 | 省光模块和功耗；单模便于未来升速 | 49、50 |
| 机房 | 改造为液冷高密度机柜，每柜 8 台以上服务器 | 40 kW 风冷每柜只能放 3 台，服务器分散导致光模块用量和布线大增 | 53 |
| 前后端分离 | 后端训练网络物理独立；前端走独立网卡，VPC 用 VXLAN/EVPN 做租户隔离 | 训练流量不受推理和管理流量干扰；隔离在 overlay 层完成 | 7、22 |
| 推理入口 | 全国多点 Anycast + CDN 边缘终结 TLS / HTTP/3，回源走专线；SSE 流式输出 | 缩短握手往返，首字延迟主要省在建连 | 13、36、37 |
| 出口 | 两家运营商 BGP 双线，按目的运营商分流，BFD 50 ms × 3；RPKI 校验收到的路由 | 快速切换；防止被劫持或泄露的路由带偏流量 | 20、29、54、55 |
| 远程访问 | 员工用 WireGuard / Mesh VPN + SSO 身份；合作方按机器、按时间单独授权；SSH 统一走堡垒机 | 零信任：按身份和设备授权，而不是按「是否在内网」 | 17、18、21、40 |
| 安全 | 前端上游清洗 + WAF + 按 API Key 限流；内网镜像流量做行为检测；BMC 网络独立 | 推理 API 的七层滥用比四层洪水更常见 | 43、44、53 |
| 运维 | 意图 YAML + 模板生成配置，变更前校验和影响评估，金丝雀下发，BGP 会话检查后自动回滚 | 2000 多台设备规模下手工变更必然出错 | 48 |
| 监控 | 光功率与 pre-FEC BER、队列丢包与 ECN 标记、PFC 暂停帧、BGP 状态、各业务 p99 延迟 | 在丢包之前发现劣化的链路 | 32、45、49 |

### 评审标准

| 维度 | 及格 | 优秀 |
| --- | --- | --- |
| 数字 | 交换机、链路、光模块数量正确 | 能用通信时间、功耗、故障频率论证取舍，而不只是列数字 |
| 取舍 | 每个选择都写了理由 | 写清楚放弃了什么、在什么条件下会改选另一个方案 |
| 故障 | 有冗余设计 | 指出共享风险（同一路电、同一根光缆、同一个控制器），并给出检测时间和恢复流程 |
| 跨层视角 | 网络本身的设计合理 | 把机房供电散热、PCIe 拓扑、应用协议、运维流程和网络作为一个整体考虑 |
| 可演进 | 满足当前 2048 卡 | 说明扩到 8 倍规模时哪些设计要推翻、哪些可以保留 |

**常见错误**：只写「用 RoCE」不写拥塞控制怎么配；把 A、B 两路供电相加计算机柜容量；忘了 PCIe 代数；出口只有冗余没有快速检测；把带外管理网和业务网混在一起；没有任何变更校验流程；监控只看「通不通」，不看 FEC 和队列。

### 提交与评审

写完后，把你的设计说明（可以附上 `design_brief.md`）发给 AI 助手（例如 Claude）或同伴，请对方按上面的评审标准逐项给出反馈：哪些地方数字不对、哪些取舍理由不充分、哪些故障场景没有考虑到，以及在更大规模下哪些设计需要改。

---

[← 第 55 讲](part10-hardware-internet/lecture-55.md) · [返回目录](../README.md) · [计算器脚本](../labs/capstone/)
