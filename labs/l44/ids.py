# 极简入侵检测：读一个 pcap 文件，用几条「行为规则」找出端口扫描、SYN 洪水、DNS 隧道和 ARP 欺骗
# 用法：python3 ids.py <文件.pcap>      （真实流量：sudo tcpdump -i eth0 -w my.pcap，抓一会儿再分析）
import collections, math, socket, struct, sys

def entropy(s):                                          # 香农熵：随机编码的数据接近 5 比特/字符，正常单词明显更低
    c = collections.Counter(s); n = len(s)
    return -sum(v / n * math.log2(v / n) for v in c.values())

def packets(path):
    with open(path, "rb") as f:
        magic = struct.unpack("<I", f.read(24)[:4])[0]
        assert magic == 0xA1B2C3D4, "只支持标准 pcap（微秒、小端），pcapng 请先用 editcap -F pcap 转换"
        while hdr := f.read(16):
            ts, us, incl, _ = struct.unpack("<IIII", hdr)
            yield ts + us / 1e6, f.read(incl)

syn_ports = collections.defaultdict(set)                 # 源 IP -> 它发过纯 SYN 的 (目标, 端口)
syn_to = collections.Counter(); ack_to = collections.Counter()   # 每个服务收到的 SYN 数、完成握手的 ACK 数
dns_q = collections.defaultdict(list)                    # 主域名 -> 查过的子域名标签
arp_seen, arp_alerted = {}, set()                        # IP -> 第一次见到的 MAC；已告警过的组合
alerts = []

for ts, fr in packets(sys.argv[1]):
    etype = struct.unpack("!H", fr[12:14])[0]
    if etype == 0x0806:                                  # ARP
        op = struct.unpack("!H", fr[20:22])[0]
        smac, sip = fr[22:28].hex(":"), socket.inet_ntoa(fr[28:32])
        old = arp_seen.setdefault(sip, smac)
        if op == 2 and old != smac and (sip, smac) not in arp_alerted:
            arp_alerted.add((sip, smac))                 # 同一对只报一次
            alerts.append(f"[ARP 欺骗] {sip} 原本在 {old}，现在 {smac} 也声称是它")
        continue
    if etype != 0x0800:
        continue
    ip = fr[14:]; ihl = (ip[0] & 0x0F) * 4; proto = ip[9]
    src, dst = socket.inet_ntoa(ip[12:16]), socket.inet_ntoa(ip[16:20]); l4 = ip[ihl:]
    if proto == 6:
        sp, dp = struct.unpack("!HH", l4[:4]); flags = l4[13]
        if flags == 0x02:                                # 只有 SYN
            syn_ports[src].add((dst, dp)); syn_to[(dst, dp)] += 1
        elif flags == 0x10:
            ack_to[(dst, dp)] += 1
    elif proto == 17 and struct.unpack("!H", l4[2:4])[0] == 53:
        q, off, labels = l4[8:], 12, []
        while q[off]:
            labels.append(q[off + 1: off + 1 + q[off]].decode(errors="replace")); off += q[off] + 1
        if len(labels) >= 3:
            dns_q[".".join(labels[-2:])].append(labels[0])

for src, targets in syn_ports.items():                   # 规则 1：一个源对很多不同端口发 SYN
    ports = {p for _, p in targets}
    if len(ports) >= 50:
        alerts.append(f"[端口扫描] {src} 向 {len({d for d, _ in targets})} 台主机的 {len(ports)} 个端口发了 SYN")
for svc, n in syn_to.items():                            # 规则 2：大量 SYN 却几乎没有完成握手
    if n >= 200 and ack_to[svc] < n * 0.1:
        alerts.append(f"[SYN 洪水] {svc[0]}:{svc[1]} 收到 {n} 个 SYN，只有 {ack_to[svc]} 个完成握手")
for dom, subs in dns_q.items():                          # 规则 3：同一个域名下大量又长又随机的子域名
    long_ = [s for s in subs if len(s) > 30 and entropy(s) > 3.5]
    if len(long_) >= 10:
        alerts.append(f"[DNS 隧道] {dom}：{len(long_)} 个长随机子域名，平均熵 "
                      f"{sum(map(entropy, long_)) / len(long_):.2f}，约外传 {sum(map(len, long_)) * 5 // 8} 字节")

print("\n".join(alerts) if alerts else "没有发现异常")
