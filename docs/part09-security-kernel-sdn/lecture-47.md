# 第 47 讲：SDN 与可编程数据平面——OpenFlow、OVS、P4

**实践目标：用一个可运行的模拟看清 SDN 的「控制器算、交换机查表」分工：第一个包触发 packet-in、控制器沿路径下发流表、后续包直接命中；再复现一个经典的 SDN 策略漏洞——安全策略「等包来了再下发」会被已经存在的转发规则绕过，然后用「主动下发 + 高优先级」修好它。**

**核心问题：传统网络里每台路由器各自运行路由协议、各自算路（第 20 讲），全网行为是几百台设备「商量」出来的。如果把「算」集中到一个控制器，交换机只负责「按表转发」，会得到什么、又会失去什么？**

### 使用场景

- **大型数据中心和 AI 集群**：几万台交换机组成的 Clos 网络（第 5 讲），由控制器统一下发路由、做流量工程。谷歌的数据中心和跨地域骨干网都是这种做法，跨地域链路的利用率因此能做得很高
- **云上的虚拟网络**：你在云控制台点几下就建好的 VPC、安全组、负载均衡，背后是控制器给每台宿主机上的虚拟交换机（如 Open vSwitch）下发流表
- **企业 SD-WAN**（第 27 讲）：控制器集中决定哪类应用走专线、哪类走互联网
- **可编程交换机**：用 P4 自定义交换机怎么解析和处理包——做带内遥测（每个包记下途经每台交换机的排队时间）、在交换机里直接做聚合计算，或实现新协议

### 交互流程

**OpenFlow 的基本交互**（交换机和控制器之间是一条 TLS 长连接）：

1. **握手**：交换机连上控制器，报告自己有哪些端口、支持哪些能力
2. **主动下发**：控制器根据全局拓扑和策略，提前给每台交换机装好流表项（flow-mod）
3. **packet-in**：包到了交换机，流表里找不到匹配项，交换机把这个包（或包头）送给控制器问「怎么办」
4. **flow-mod + packet-out**：控制器算出路径，给沿途交换机装上流表，再把刚才那个包交还给交换机发出去
5. **之后同类的包**全部在交换机里按流表处理，不再经过控制器
6. **统计与事件**：控制器定期读取每条流表的命中计数和字节数；端口断开等事件会主动通知控制器，控制器重新算路、改流表

**一条流表项**由三部分组成：**匹配**（入端口、MAC、IP、端口号等任意字段的组合）、**优先级**、**动作**（从某端口发出、丢弃、改写字段、送控制器、打 VLAN 标签……）。交换机按优先级从高到低找第一条匹配的。

### 关键机制

**主动（proactive）与被动（reactive）**

|  | 被动：来了再问 | 主动：提前装好 |
| --- | --- | --- |
| 第一个包 | 要绕控制器一圈，多几毫秒 | 直接转发 |
| 流表占用 | 只装真正用到的 | 要为所有可能的流量装好，表项多 |
| 控制器压力 | 新流越多压力越大，可能被攻击者用大量新流打垮 | 只在拓扑或策略变化时工作 |
| 控制器挂了 | 新流全部无法建立 | 已有流表继续工作 |
| 典型用法 | 实验网络、早期 SDN | 生产数据中心几乎都用这种 |

- **规则冲突是 SDN 的头号隐患**：本讲实验会看到，一条「去 h3 都走 2 号口」的转发规则，加上一条「SSH 到 h3 要拦下」的安全策略，如果安全策略是被动、按需下发的，它根本没有机会生效——包已经被转发规则匹配走了，永远不会再 packet-in。生产环境的做法是：安全策略主动下发、优先级高于一切转发规则，并在变更前用工具验证「是否存在能绕过策略的路径」
- **Open vSwitch（OVS）**：最常用的软件交换机，跑在 Linux 宿主机上，支持 OpenFlow。OpenStack、很多云厂商和 K8s 网络插件都用它（或用 eBPF 实现同样的事，第 46 讲）
- **P4：连「怎么解析包」都可编程**：OpenFlow 只能匹配它预先定义好的字段。P4 让你写清楚三件事：解析器（包头长什么样、怎么一层层拆开）、匹配-动作流水线（查哪些表、做什么动作）、重新组装。编译后下载到可编程交换芯片或软件交换机里运行。一段典型的 P4 表定义大致是这样：

```text
table ipv4_forward {
    key     = { hdr.ipv4.dst_addr : lpm; }          // 按目的地址最长前缀匹配
    actions = { set_next_hop; drop; }
    size    = 65536;
}
```

- **SDN 的代价**：控制器成为关键依赖（通常做三副本集群）；控制器与交换机之间的网络（带外管理网）要单独保障；全网的行为取决于控制器软件的正确性——一个 bug 能同时影响所有交换机

### 动手实践

**第一步：运行 SDN 模拟**。存为 `sdn_sim.py`：

```python
# SDN 模拟：交换机只会「查流表、按动作执行」，查不到就把包交给控制器（packet-in）；
# 控制器掌握全网拓扑，算好路径后把流表项一次性下发到沿途每台交换机（flow-mod）。
# 拓扑：h1 ─ s1 ─ s2 ─ s3 ─ h3，另有 h2 挂在 s2 上。
# 同一组流量跑两遍：策略「等包来了再查」（被动）和「一开始就下发」（主动），对比结果。用法：python3 sdn_sim.py
import collections

class Switch:
    def __init__(self, name, ctrl):
        self.name, self.ctrl, self.table, self.ports = name, ctrl, [], {}   # 流表：每项含优先级、匹配条件、动作、命中次数
    def receive(self, pkt, in_port, trace):
        for entry in sorted(self.table, key=lambda e: -e["prio"]):         # 按优先级从高到低找第一条匹配的
            if all(pkt.get(k) == v for k, v in entry["match"].items()):
                entry["hits"] += 1
                trace.append(f"{self.name}: 命中流表 {entry['match']} → {entry['action']}")
                return self.do(entry["action"], pkt, trace)
        trace.append(f"{self.name}: 流表未命中 → packet-in 给控制器")
        self.ctrl.packet_in(self, pkt, in_port, trace)
    def do(self, action, pkt, trace):
        if action == "drop":
            trace.append(f"{self.name}: 丢弃"); return
        peer = self.ports[action]                                          # 动作是「从某个端口发出」
        if isinstance(peer, str):
            trace.append(f"{self.name}: 送达 {peer}")
        else:
            peer[0].receive(pkt, peer[1], trace)

class Controller:
    def __init__(self):
        self.switches, self.hosts, self.links, self.policies, self.flowmods = {}, {}, collections.defaultdict(dict), [], 0
    def path(self, src_sw, dst_sw):                                       # 全局视角下的最短路（广度优先）
        prev, q = {src_sw: None}, collections.deque([src_sw])
        while q:
            u = q.popleft()
            for v in self.links[u]:
                if v not in prev: prev[v] = u; q.append(v)
        p, n = [], dst_sw
        while n: p.append(n); n = prev[n]
        return p[::-1]
    def push_policy(self, pol):                                            # 一条策略，下发到全网每台交换机，优先级高于转发
        for s in self.switches.values():
            s.table.append({"prio": 200, "match": dict(pol), "action": "drop", "hits": 0}); self.flowmods += 1
    def packet_in(self, sw, pkt, in_port, trace):
        for pol in self.policies:                                          # 被动模式：包来了才查策略
            if all(pkt.get(k) == v for k, v in pol.items()):
                self.push_policy(pol)
                trace.append(f"控制器：命中策略 {pol}，向全部 {len(self.switches)} 台交换机下发 drop")
                return sw.receive(pkt, in_port, trace)
        dst_sw, dst_port = self.hosts[pkt["dst"]]
        hops = self.path(sw.name, dst_sw)
        for i, name in enumerate(hops):                                    # 沿途每台交换机各装一条「去 dst 走哪个口」
            out = dst_port if name == dst_sw else self.links[name][hops[i + 1]]
            self.switches[name].table.append({"prio": 100, "match": {"dst": pkt["dst"]}, "action": out, "hits": 0})
            self.flowmods += 1
        trace.append(f"控制器：算出路径 {' → '.join(hops)}，下发 {len(hops)} 条流表")
        sw.receive(pkt, in_port, trace)                                    # 把这个包放回去重新查表（packet-out）

def build():
    ctrl = Controller()
    for n in ("s1", "s2", "s3"):
        ctrl.switches[n] = Switch(n, ctrl)
    def link(a, pa, b, pb):
        ctrl.switches[a].ports[pa] = (ctrl.switches[b], pb); ctrl.switches[b].ports[pb] = (ctrl.switches[a], pa)
        ctrl.links[a][b], ctrl.links[b][a] = pa, pb
    link("s1", 2, "s2", 1); link("s2", 2, "s3", 1)
    for h, sw, port in (("h1", "s1", 1), ("h2", "s2", 3), ("h3", "s3", 2)):
        ctrl.switches[sw].ports[port] = h; ctrl.hosts[h] = (sw, port)
    return ctrl

POLICY = {"dst": "h3", "dport": 22}                                        # 运维只写一条：谁都不许 SSH 到 h3

def send(ctrl, src, dst, dport, title):
    sw, port = ctrl.hosts[src]; trace = []
    ctrl.switches[sw].receive({"src": src, "dst": dst, "dport": dport}, port, trace)
    print(f"\n【{title}】{src} → {dst}:{dport}"); print("  " + "\n  ".join(trace))

for proactive in (False, True):
    print("\n" + "=" * 20, "主动下发策略" if proactive else "被动：等包来了再查策略", "=" * 20)
    ctrl = build()
    if proactive:
        ctrl.push_policy(POLICY)                                           # 上线前就把策略装到所有交换机
    else:
        ctrl.policies.append(POLICY)
    send(ctrl, "h1", "h3", 443, "第一个包：交换机不认识，要问控制器")
    send(ctrl, "h1", "h3", 443, "第二个包：流表已装好，直接转发")
    send(ctrl, "h2", "h3", 443, "另一台主机去 h3：路上的流表可以复用")
    send(ctrl, "h1", "h3", 22,  "SSH 到 h3：应该被策略拦下")
    print(f"\n控制器共下发 {ctrl.flowmods} 条流表；各交换机现在的流表：")
    for s in ctrl.switches.values():
        for e in sorted(s.table, key=lambda e: -e["prio"]):
            print(f"  {s.name}  优先级 {e['prio']}  匹配 {e['match']}  动作 {e['action']}  命中 {e['hits']} 次")
```

我在本机实测的输出（节选）：

```text
==================== 被动：等包来了再查策略 ====================
【第一个包：交换机不认识，要问控制器】h1 → h3:443
  s1: 流表未命中 → packet-in 给控制器
  控制器：算出路径 s1 → s2 → s3，下发 3 条流表
  s1: 命中流表 {'dst': 'h3'} → 2
  s2: 命中流表 {'dst': 'h3'} → 2
  s3: 命中流表 {'dst': 'h3'} → 2
  s3: 送达 h3
【另一台主机去 h3：路上的流表可以复用】h2 → h3:443
  s2: 命中流表 {'dst': 'h3'} → 2
  s3: 命中流表 {'dst': 'h3'} → 2
  s3: 送达 h3
【SSH 到 h3：应该被策略拦下】h1 → h3:22
  s1: 命中流表 {'dst': 'h3'} → 2
  s2: 命中流表 {'dst': 'h3'} → 2
  s3: 命中流表 {'dst': 'h3'} → 2
  s3: 送达 h3                              ← 策略被绕过了！

==================== 主动下发策略 ====================
【SSH 到 h3：应该被策略拦下】h1 → h3:22
  s1: 命中流表 {'dst': 'h3', 'dport': 22} → drop
  s1: 丢弃

控制器共下发 6 条流表；各交换机现在的流表：
  s1  优先级 200  匹配 {'dst': 'h3', 'dport': 22}  动作 drop  命中 1 次
  s1  优先级 100  匹配 {'dst': 'h3'}  动作 2  命中 2 次
  ……
```

读法：

- 被动模式下，第一个 HTTPS 包触发了 packet-in，控制器装上了「去 h3 一律走 2 号口」；之后的 SSH 包直接被这条规则匹配，**控制器根本没机会看到它**，策略形同虚设。这不是模拟器的 bug，而是真实 SDN 控制器里出现过的一类问题
- 主动模式下，高优先级的 drop 规则在任何流量之前就装好了，SSH 包在第一跳 s1 就被丢弃，还没进入网络内部
- h2 去 h3 时没有 packet-in：s2 上已经有前面为 h1 装的规则。按目的地址匹配的规则天然可以被不同来源复用，这也是控制器能少装很多表项的原因

**第二步：用 Open vSwitch 做真的**（需要一台装了 `openvswitch-switch` 的 Linux 虚拟机，未在本机实测）

```bash
sudo ovs-vsctl add-br br0
for i in 1 2; do
  sudo ip netns add h$i
  sudo ip link add h$i-eth type veth peer name h$i-ovs
  sudo ip link set h$i-eth netns h$i
  sudo ovs-vsctl add-port br0 h$i-ovs && sudo ip link set h$i-ovs up
  sudo ip netns exec h$i ip addr add 10.0.0.$i/24 dev h$i-eth
  sudo ip netns exec h$i ip link set h$i-eth up
done

sudo ovs-ofctl dump-flows br0                # 默认只有一条 actions=NORMAL：当成普通交换机自学习转发
sudo ip netns exec h1 ping -c 2 10.0.0.2     # 通

# 加一条高优先级规则：任何人都不许 SSH 到 10.0.0.2
sudo ovs-ofctl add-flow br0 "priority=200,tcp,nw_dst=10.0.0.2,tp_dst=22,actions=drop"
sudo ip netns exec h2 sh -c 'nc -l -p 22 &'
sudo ip netns exec h1 nc -zv -w 2 10.0.0.2 22    # 超时
sudo ovs-ofctl dump-flows br0                # 看那条 drop 规则的 n_packets 在涨

# 再把转发改成纯手工流表：删掉 NORMAL，只按端口互转
sudo ovs-ofctl del-flows br0
sudo ovs-ofctl add-flow br0 "in_port=h1-ovs,actions=output:h2-ovs"
sudo ovs-ofctl add-flow br0 "in_port=h2-ovs,actions=output:h1-ovs"
sudo ip netns exec h1 ping -c 2 10.0.0.2     # 仍然通：现在这台「交换机」完全由你写的规则驱动
```

**完成标准**

- [ ] 能对着模拟输出讲清 packet-in、flow-mod、packet-out 各自发生在哪一步
- [ ] 能解释被动模式下策略被绕过的原因，并说出两种修复方式（主动下发；或让 packet-in 时下发的转发规则也包含端口号，粒度足够细）
- [ ] （有 Linux 虚拟机时）在 OVS 上用自己写的流表替换掉 NORMAL，并看到计数器在涨

### 自测题

1. 攻击者每秒发起十万个源端口各不相同的新连接，对被动模式的 SDN 网络会造成什么后果？
2. 为什么生产数据中心几乎都用主动下发，而且即使控制器全部宕机，网络也能继续转发已有流量？
3. OpenFlow 和 P4 都叫「可编程网络」，它们可编程的东西有什么不同？

**参考答案**

1. 每个新流都会 packet-in 给控制器，控制器和交换机到控制器的链路被打满，正常的新连接也无法建立；按细粒度匹配的话，交换机流表也会被塞满。这就是 SDN 版的「SYN 洪水」，对策是主动下发、粗粒度规则和对 packet-in 限速。
2. 主动下发让交换机里已有完整的转发表，控制器只在拓扑或策略变化时才需要参与；流量本身从不经过控制器，所以控制器宕机只影响「变化」，不影响「转发」。
3. OpenFlow 可编程的是「表里装什么规则」，能匹配的字段和能做的动作都是协议预先定义的；P4 连「有哪些字段、怎么解析包、有几张表、表怎么串起来」都由你定义，可以支持全新的协议格式。

---

[← 第 46 讲](lecture-46.md) · [第九部分：安全攻防、内核与可编程网络](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l47/) · [第 48 讲 →](lecture-48.md)
