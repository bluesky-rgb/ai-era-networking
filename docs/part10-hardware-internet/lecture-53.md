# 第 53 讲：机房与数据中心物理基础设施

**实践目标：算出一个机柜能放几台 GPU 服务器、是空间还是供电先卡住，估算一个 1024 卡集群需要多少个机柜、多少电；再用一个模拟的 BMC 体验「带外管理」——主机关机了，照样能通过网络查看它的功耗和温度，并远程开关机。**

**核心问题：网络设备和服务器不是悬在空中的。它们要装进机柜、接上电、把热量排出去、在出故障时还能有人（或程序）够得着。这些物理条件，为什么在 AI 时代突然变成了网络设计的头号约束？**

### 使用场景

- **AI 集群建设**：一台 8 卡 GPU 服务器满载约 10 kW 以上，相当于传统机房一整个机柜的供电。机柜里能放几台服务器，直接决定了服务器到交换机的距离，进而决定能不能用便宜的铜缆（第 50 讲）
- **机房选址与改造**：老机房每柜只有几 kW 供电、全靠风冷，放不了 GPU；新建 AI 机房按每柜几十到上百 kW 设计，并引入液冷
- **远程运维**：机房可能在几百公里外，服务器死机、系统装坏、网络配置改错把自己锁在外面时，只能靠独立的带外管理网络救回来

### 交互流程

**一个机柜从「通电」到「上线」**

1. **供电**：市电经变压器、UPS（不间断电源，断电时由电池顶上）和柴油发电机，送到机柜的 **PDU**（机柜电源分配单元）。重要设备都有两个电源模块，分别接 A、B 两路完全独立的供电，任何一路断电都不影响运行
2. **散热**：服务器前面吸冷风、后面吹热风。机柜面对面、背对背排列，形成「冷通道」和「热通道」，再把其中一种通道封闭起来，防止冷热空气混合。功率再高，风已经带不走热量，就要用液冷：冷板贴在 GPU 和 CPU 上，冷却液把热量带到机柜外的换热设备，或者把整台服务器泡在绝缘液体里（浸没式）
3. **布线**：
   - **ToR（柜顶交换机）**：每个机柜顶部放一台交换机，柜内服务器用短铜缆接上去，交换机再用光纤上联。线短、好维护，是最常见的方式
   - **EoR / MoR（列头 / 列中）**：一排机柜共用放在这一排头部或中间的交换机，服务器用较长的线缆接过去，交换机数量少，但布线多
   - **结构化布线**：机柜之间、楼层之间的光纤预先铺设好，终结在配线架上；需要连接时只在配线架上插跳线。这就是第 50 讲里「经两次配线架」的来历
4. **带外管理**：每台服务器上有一块独立的小电脑 **BMC**，有自己的网口和 IP，接在一张独立的管理网上。交换机、PDU 也有管理口，交换机还有串口，通过串口服务器（console server）汇集到管理网。管理网通常还有一条独立的出口（例如 4G 路由器），保证主网络完全瘫痪时仍然够得着设备

### 关键机制

**机柜的三个约束：空间、供电、散热**

| 机柜类型 | 每柜供电（大致） | 散热 | 能放什么 |
| --- | --- | --- | --- |
| 传统企业机房 | 5–12 kW | 风冷 | 十几台普通服务器，或 1 台 GPU 服务器 |
| 高密度风冷 | 20–40 kW | 风冷 + 冷热通道封闭 | 2–4 台 8 卡 GPU 服务器 |
| 液冷 AI 机柜 | 100 kW 以上 | 冷板或浸没式液冷 | 整机柜设计的 GPU 系统，几十张 GPU 在一个机柜里用铜缆高速互联（第 11 讲） |

- **为什么功率密度会影响网络设计**：每个机柜能放的 GPU 越少，同样规模的集群就要摊到越多机柜里，服务器到交换机的距离就越远，铜缆够不着，只能用光模块——成本和功耗都上去了。反过来，液冷让几十张 GPU 挤进一个机柜，机柜内部的连接就可以全用铜缆（甚至走背板）
- **PUE（电能使用效率）**：整个机房总耗电 ÷ IT 设备耗电。1.5 表示每 1 度电给服务器，还要另外花 0.5 度给制冷和配电损耗。液冷和自然冷却能把 PUE 降到 1.1–1.2
- **双路供电的真正含义**：A、B 两路各自都要能扛下**整个机柜的全部负载**，所以「每路 40 kW」的机柜，实际只能放 40 kW 的设备，而不是 80 kW——这一点在规划时最常被算错
- **带外管理的标准接口**：老一代是 IPMI（基于 UDP 的二进制协议），新一代是 **Redfish**（基于 HTTPS 和 JSON 的 REST 接口，和第 37 讲的普通 Web API 一样）。用 Redfish 可以查询功耗、温度、风扇、硬件故障日志，远程开关机，挂载安装镜像，以及升级固件
- **带外管理网本身就是攻击目标**：BMC 拥有对服务器的完全控制权，固件漏洞历史上屡见不鲜。管理网必须和业务网物理或逻辑隔离、只允许跳板机访问（第 40 讲），并及时升级 BMC 固件

### 动手实践

**第一步：机柜与机房规划**。存为 `rack_plan.py`：

```python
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
```

我在本机实测的输出：

```text
传统机房机柜（每路供电 12 kW，风冷）
  通用 2U 服务器        放 15 台（先被供电卡住），总功耗  12.0 kW，散热需带走约   40944 BTU/h
  8 卡 GPU 服务器（风冷）  放  1 台（先被供电卡住），总功耗  10.2 kW，散热需带走约   34802 BTU/h
  8 卡 GPU 服务器（新一代） 一台都放不下：单台 14.3 kW 已超过每路供电上限

高密度风冷机柜（每路供电 40 kW，风冷 + 冷热通道封闭）
  通用 2U 服务器        放 19 台（先被空间卡住），总功耗  15.2 kW，散热需带走约   51862 BTU/h
  8 卡 GPU 服务器（风冷）  放  3 台（先被供电卡住），总功耗  30.6 kW，散热需带走约  104407 BTU/h
  8 卡 GPU 服务器（新一代） 放  2 台（先被供电卡住），总功耗  28.6 kW，散热需带走约   97583 BTU/h

液冷机柜（每路供电 130 kW，冷板 / 浸没液冷）
  通用 2U 服务器        放 19 台（先被空间卡住），总功耗  15.2 kW，散热需带走约   51862 BTU/h
  8 卡 GPU 服务器（风冷）  放  4 台（先被空间卡住），总功耗  40.8 kW，散热需带走约  139210 BTU/h
  8 卡 GPU 服务器（新一代） 放  3 台（先被空间卡住），总功耗  42.9 kW，散热需带走约  146375 BTU/h

1024 张卡 = 128 台 8 卡服务器，每柜 4 台 → 32 个计算机柜
  IT 负载约 1.38 MW；PUE 1.5 时整个机房约 2.07 MW（多出来的 0.69 MW 主要是制冷）
  IT 负载约 1.38 MW；PUE 1.2 时整个机房约 1.65 MW（多出来的 0.28 MW 主要是制冷）
```

读法：

- 传统机房机柜**一台**新一代 GPU 服务器都放不下——不是空间不够，是电不够
- 在 130 kW 的液冷机柜里放传统风冷形态的 GPU 服务器，最后卡住的反而是空间（只用了约三分之一的供电能力）。这就是液冷 AI 机柜通常配套「整机柜设计」的高密度 GPU 系统的原因：供电、散热、空间要一起匹配
- 一个 1024 卡的集群，IT 负载就要约 1.4 MW，算上制冷接近 2 MW，相当于一个小型工厂。AI 机房的选址首先看的是电

**第二步：用模拟 BMC 体验带外管理**。存为 `redfish_mock.py`：

```python
# 带外管理：每台服务器上都有一块独立的小电脑（BMC），有自己的网口和 IP，主机关机甚至死机时也能访问。
# 这里用一个模拟的 BMC 演示 Redfish（BMC 的标准 HTTP/JSON 接口）：查电源、温度，然后远程重启。
# 用法：python3 redfish_mock.py      （真实设备上把地址换成 BMC 的 IP，并带上用户名密码）
import json, threading, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

STATE = {"power": "On", "watts": 9850, "inlet": 24, "gpu": 71}
class BMC(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        routes = {
            "/redfish/v1/Systems/1": {"Id": "1", "PowerState": STATE["power"], "Model": "GPU-Server-8X"},
            "/redfish/v1/Chassis/1/Power": {"PowerControl": [{"PowerConsumedWatts": STATE["watts"] if STATE["power"] == "On" else 35}]},
            "/redfish/v1/Chassis/1/Thermal": {"Temperatures": [
                {"Name": "Inlet", "ReadingCelsius": STATE["inlet"]}, {"Name": "GPU0", "ReadingCelsius": STATE["gpu"]}]},
        }
        self.reply(routes[self.path]) if self.path in routes else self.reply({"error": "not found"}, 404)
    def do_POST(self):
        if self.path == "/redfish/v1/Systems/1/Actions/ComputerSystem.Reset":
            action = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["ResetType"]
            STATE["power"] = "Off" if action == "ForceOff" else "On"
            self.reply({"Status": "OK"})

srv = HTTPServer(("127.0.0.1", 0), BMC)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_port}/redfish/v1"

def get(path): return json.load(urllib.request.urlopen(base + path))
def post(path, obj):
    req = urllib.request.Request(base + path, json.dumps(obj).encode(), {"Content-Type": "application/json"})
    urllib.request.urlopen(req)

def status():
    s, p, t = get("/Systems/1"), get("/Chassis/1/Power"), get("/Chassis/1/Thermal")
    temps = "，".join(f"{x['Name']} {x['ReadingCelsius']}°C" for x in t["Temperatures"])
    print(f"  型号 {s['Model']}，电源 {s['PowerState']}，功耗 {p['PowerControl'][0]['PowerConsumedWatts']} W，{temps}")

print("读取 BMC：");                   status()
print("通过带外网络强制关机：");       post("/Systems/1/Actions/ComputerSystem.Reset", {"ResetType": "ForceOff"}); status()
print("再开机：");                     post("/Systems/1/Actions/ComputerSystem.Reset", {"ResetType": "On"}); status()
```

我在本机实测的输出：

```text
读取 BMC：
  型号 GPU-Server-8X，电源 On，功耗 9850 W，Inlet 24°C，GPU0 71°C
通过带外网络强制关机：
  型号 GPU-Server-8X，电源 Off，功耗 35 W，Inlet 24°C，GPU0 71°C
再开机：
  型号 GPU-Server-8X，电源 On，功耗 9850 W，Inlet 24°C，GPU0 71°C
```

注意关机后功耗还有 35 W：那是 BMC 自己和待机电路在耗电——**主机关了，BMC 还活着**，这正是带外管理能工作的原因。路径和字段名与真实 Redfish 一致（真实设备的 Chassis、Systems 编号可能不同，先 GET `/redfish/v1/Systems` 查看列表）。在有 BMC 的真实服务器上（未在本机实测）：

```bash
curl -sk -u admin:密码 https://<BMC地址>/redfish/v1/Systems | python3 -m json.tool
curl -sk -u admin:密码 https://<BMC地址>/redfish/v1/Chassis/<编号>/Power | python3 -m json.tool
ipmitool -I lanplus -H <BMC地址> -U admin -P 密码 sdr     # 老式 IPMI：列出所有传感器读数
```

**完成标准**

- [ ] 能说清楚 A/B 双路供电下，「每路 40 kW」的机柜最多能放多少 kW 的设备
- [ ] 能解释机柜功率密度如何影响「服务器到交换机用铜缆还是光纤」
- [ ] 跑通模拟 BMC，并能说出带外管理网为什么要和业务网分开

### 自测题

1. 一个机房每柜供电 12 kW，客户要求部署 64 台 8 卡 GPU 服务器，你会怎么回应？
2. 网络工程师改错了核心交换机的配置，导致整个机房和外界失联，还有什么办法远程恢复？
3. 为什么说「液冷」也是一个网络话题？

**参考答案**

1. 每柜只能放 1 台，需要 64 个机柜，服务器之间距离远，网卡到交换机几乎都要用光模块，成本和功耗大增；而且 12 kW 机柜通常也没有足够的散热能力支撑满载。应建议改到高密度或液冷机房，或者分期部署。
2. 通过带外管理网：用独立出口登录串口服务器，连到交换机的串口回滚配置。前提是平时就建好了带外网，并且有独立于主网络的出口。
3. 液冷决定了一个机柜能放多少 GPU，进而决定 GPU 之间、GPU 到交换机之间的距离，也就决定了能不能用铜缆和高速背板互联、需要多少光模块、网络总功耗是多少。

---

[← 第 52 讲](lecture-52.md) · [第十部分：硬件、物理基础设施与互联网结构](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l53/) · [第 54 讲 →](lecture-54.md)
