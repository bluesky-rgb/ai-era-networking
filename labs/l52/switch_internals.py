# 交换机内部的三个关键问题：查表怎么查、包在里面停多久、缓冲区够不够
# 用法：python3 switch_internals.py
import ipaddress, random

# ---- 1. 最长前缀匹配（LPM）：路由表里可能同时有 10.0.0.0/8、10.1.0.0/16、10.1.2.0/24 ----
ROUTES = {"0.0.0.0/0": "上联口", "10.0.0.0/8": "端口 1", "10.1.0.0/16": "端口 2",
          "10.1.2.0/24": "端口 3", "10.1.2.128/25": "端口 4"}

class Trie:                                    # 软件路由器的做法：按位建一棵二叉树，沿目的地址逐位往下走
    def __init__(self): self.root = {}
    def add(self, prefix, port):
        net, node = ipaddress.ip_network(prefix), self.root
        bits = format(int(net.network_address), "032b")[:net.prefixlen]
        for b in bits: node = node.setdefault(b, {})
        node["port"] = port
    def lookup(self, ip):
        node, best, steps = self.root, None, 0
        for b in format(int(ipaddress.ip_address(ip)), "032b"):
            best = node.get("port", best)
            if b not in node: break
            node, steps = node[b], steps + 1
        return node.get("port", best), steps

def tcam(ip):                                  # 硬件的做法：TCAM 里每一行「值 + 掩码」同时比较，一个时钟周期出结果
    rows = sorted(ROUTES.items(), key=lambda r: -ipaddress.ip_network(r[0]).prefixlen)   # 越长的前缀放越靠前（优先级越高）
    a = int(ipaddress.ip_address(ip))
    hits = [port for p, port in rows if a & int(ipaddress.ip_network(p).netmask) == int(ipaddress.ip_network(p).network_address)]
    return hits[0], len(rows)                  # 所有行并行比较，取第一个命中的

t = Trie()
for p, port in ROUTES.items(): t.add(p, port)
print("最长前缀匹配：")
for ip in ("10.1.2.200", "10.1.2.5", "10.1.9.9", "10.200.0.1", "8.8.8.8"):
    (p1, steps), (p2, rows) = t.lookup(ip), tcam(ip)
    print(f"  {ip:12} → {p1:6}（前缀树走了 {steps:2} 步；TCAM {rows} 行同时比较、一步出结果：{p2}）")

# ---- 2. 存储转发 vs 直通：包在每台交换机里要停多久？ ----
print("\n每经过一台交换机增加的「串行化等待」（不含排队；直通只需等收到包头约 64 字节就能开始转发）")
for gbps in (10, 100, 400):
    for size in (64, 1500, 9000):
        sf = size * 8 / gbps / 1000                # 微秒：要把整个包收完才能转发
        ct = 64 * 8 / gbps / 1000
        print(f"  {gbps:>3}G  {size:>5} 字节包：存储转发 {sf:6.3f} µs   直通 {ct:6.3f} µs   三跳累计差 {3 * (sf - ct):6.3f} µs")

# ---- 3. 突发与缓冲区：32 台服务器同时向同一个出口发 256 KB（AllReduce、存储读写时很常见） ----
def incast(buffer_mb, senders=32, burst_kb=256, port_gbps=400):
    in_rate = senders * port_gbps                  # 32 条入链路同时满速进来
    total = senders * burst_kb * 1024 * 8 / 1e9    # Gb
    t_in = total / in_rate                         # 秒：全部进来用的时间
    queued = total - t_in * port_gbps              # 进来的同时出口只能送走这么多，其余要排队
    buf = buffer_mb * 8 / 1000                     # Gb
    dropped = max(0, queued - buf)
    max_delay = min(queued, buf) / port_gbps * 1e6 # 微秒：队尾的包要等多久
    return dropped / total, max_delay
print("\n32 对 1 的突发，出口 400G：")
for name, mb in (("浅缓冲（每口约 0.5 MB，常见于数据中心交换芯片的单口可用份额）", 0.5),
                 ("中等（每口可借用 8 MB 共享缓冲）", 8),
                 ("深缓冲（外挂 HBM/DRAM，每口可达几百 MB）", 200)):
    loss, delay = incast(mb)
    print(f"  {name}\n      丢弃 {loss:5.1%}，最慢的包排队 {delay:7.1f} µs")
