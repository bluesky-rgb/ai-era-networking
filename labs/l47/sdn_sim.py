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
