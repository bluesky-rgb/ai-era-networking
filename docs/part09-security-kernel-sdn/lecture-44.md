# 第 44 讲：入侵检测与流量分析

**实践目标：生成一份混入了端口扫描、SYN 洪水、DNS 隧道和 ARP 欺骗的抓包文件，自己写一个检测器把四种攻击全部找出来；再用同样的思路写一条 Suricata 规则，理解「特征检测」和「行为检测」的区别。**

**核心问题：网络里每秒上万个包，绝大多数正常。怎么从里面挑出那几个可疑的？挑错了（误报）或漏掉了（漏报）各会怎样？**

### 使用场景

- **企业安全运营**：在出口和核心交换机旁路部署检测系统，发现内网主机被控制后的扫描、横向移动、数据外传
- **事后调查**：出事后翻查保存的流量记录（NetFlow、Zeek 日志、部分抓包），还原攻击者什么时候进来、拿走了什么
- **云上和容器环境**：看不到物理链路，就在虚拟交换机、eBPF（第 46 讲）或云厂商的流日志上做检测
- **AI 服务的滥用检测**：异常的请求频率、来源分布和 token 消耗，本质上和网络异常检测是同一套方法

### 交互流程

一套检测系统的数据流：

1. **取流量**：交换机端口镜像（SPAN）或在线路上串一个分光器（TAP），把流量复制一份给检测设备。旁路部署不影响业务，代价是只能告警、不能拦截；串在链路中间的叫 IPS，可以直接丢弃恶意包
2. **解码与重组**：把包解析成以太网 / IP / TCP / 应用层字段；把乱序的 TCP 段重新拼成完整的数据流（否则攻击者把恶意内容拆在两个包里就能绕过）
3. **检测**：两类方法并用——
   - **特征检测**：匹配已知攻击的「指纹」，如某个漏洞利用的字节串、某个恶意软件的通信域名。准、快，但只认识见过的攻击
   - **行为 / 异常检测**：统计「谁在和谁说话、多频繁、多大量」，偏离正常就告警。能发现新攻击，但阈值难调，误报多
4. **告警与关联**：告警送进 SIEM 平台，和登录日志、主机日志关联，判断是不是真的攻击

### 关键机制

**本讲四条行为规则，每条都对应第 43 讲的一种攻击**

| 攻击 | 在流量里的样子 | 规则 |
| --- | --- | --- |
| 端口扫描 | 一个源地址向大量不同端口发纯 SYN | 同一来源的 SYN 涉及的目标端口数 ≥ 50 |
| SYN 洪水 | 一个服务收到大量 SYN，但几乎没有完成握手的 ACK | SYN ≥ 200 且完成握手 < 10% |
| DNS 隧道 | 同一个域名下大量又长又随机的子域名 | 标签长度 > 30 且香农熵 > 3.5 的查询 ≥ 10 个 |
| ARP 欺骗 | 同一个 IP 先后由两个不同的 MAC 宣称 | IP → MAC 的绑定发生变化 |

- **熵**：衡量一串字符「有多随机」。英文单词和常见域名的熵大约 2.5–3.5 比特/字符，Base32 编码的随机数据接近 5。用熵区分「正常长域名」和「编码过的数据」比单纯看长度准得多
- **误报和漏报的权衡**：阈值调低，CDN、杀毒软件那些带长哈希的域名就会被当成隧道（误报）；调高，攻击者把每秒查询数压低、把数据切得更短，就能溜过去（漏报）。实际做法是加白名单、按主机建立基线、多条弱信号组合后再告警
- **加密流量怎么检测**：内容看不到，但仍然能看到元数据——连谁（IP、SNI 里的域名）、连多久、包大小和时间的规律、TLS 握手指纹（JA3 / JA4：客户端支持哪些加密套件和扩展，不同程序各有特征）。很多恶意软件就是靠这些被识别出来的
- **主流工具**：Suricata 和 Snort 以特征规则为主，也能做协议解析；Zeek 把流量翻译成结构化日志（conn.log、dns.log、ssl.log……），适合用脚本和数据分析做行为检测；NetFlow / IPFIX 只记录「谁和谁、多少字节」，数据量小，适合长期保存

### 动手实践

**第一步：生成一份带攻击的抓包文件**。存为 `gen_pcap.py`：

```python
# 生成一份「混入了攻击」的抓包文件 sample.pcap，给 ids.py 练手（标准 pcap 格式，也能用 Wireshark 打开）
# 内容：正常网页访问和 DNS 查询 + 一次端口扫描 + 一次 SYN 洪水 + 一段 DNS 隧道 + 一次 ARP 欺骗
import base64, os, random, socket, struct

random.seed(7)
frames, t = [], 1_700_000_000.0
def mac(s): return bytes.fromhex(s.replace(":", ""))
GW_MAC, PC_MAC, EVIL_MAC = mac("02:00:00:00:00:01"), mac("02:00:00:00:00:10"), mac("02:00:00:00:00:66")

def add(frame, dt=0.01):
    global t; t += dt; frames.append((t, frame))

def ip_pkt(src, dst, proto, payload):
    return struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(payload), 0, 0, 64, proto, 0,
                       socket.inet_aton(src), socket.inet_aton(dst)) + payload

def tcp(src, dst, sp, dp, flags, data=b""):
    seg = struct.pack("!HHIIBBHHH", sp, dp, 1, 1, 5 << 4, flags, 65535, 0, 0) + data
    add(PC_MAC + GW_MAC + b"\x08\x00" + ip_pkt(src, dst, 6, seg))

def dns(src, name):
    q = struct.pack("!HHHHHH", random.getrandbits(16), 0x0100, 1, 0, 0, 0)
    q += b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0" + struct.pack("!HH", 16, 1)
    add(PC_MAC + GW_MAC + b"\x08\x00" + ip_pkt(src, "192.168.1.1", 17, struct.pack("!HHHH", 40000, 53, 8 + len(q), 0) + q))

def arp_reply(sender_mac, sender_ip, target_ip):
    body = struct.pack("!HHBBH", 1, 0x0800, 6, 4, 2) + sender_mac + socket.inet_aton(sender_ip) + PC_MAC + socket.inet_aton(target_ip)
    add(PC_MAC + sender_mac + b"\x08\x06" + body)

# 1) 正常流量：网关先正常应答 ARP，然后若干次网页访问和普通 DNS 查询
arp_reply(GW_MAC, "192.168.1.1", "192.168.1.10")
for i in range(30):
    dns("192.168.1.10", random.choice(["www.example.com", "api.github.com", "pypi.org", "cdn.jsdelivr.net"]))
    sp = 50000 + i
    for fl in (0x02, 0x12, 0x10):                       # 三次握手：SYN、SYN-ACK、ACK
        tcp("192.168.1.10", "93.184.216.34", sp, 443, fl)
    tcp("192.168.1.10", "93.184.216.34", sp, 443, 0x18, b"x" * 300)
    tcp("192.168.1.10", "93.184.216.34", sp, 443, 0x11)

# 2) 端口扫描：192.168.1.66 在 3 秒内对 192.168.1.20 的 300 个端口各发一个 SYN
for port in range(1, 301):
    tcp("192.168.1.66", "192.168.1.20", 61000, port, 0x02)

# 3) SYN 洪水：大量伪造源地址对 192.168.1.20:80 发 SYN，没有一个完成握手
for _ in range(400):
    tcp(f"10.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}", "192.168.1.20",
        random.randint(1024, 65535), 80, 0x02)

# 4) DNS 隧道：把一份「文件」编码进一长串子域名里往外送
secret = os.urandom(1500)
chunks = base64.b32encode(secret).decode().rstrip("=").lower()
for i in range(0, len(chunks), 50):
    dns("192.168.1.30", f"{chunks[i:i+50]}.{i // 50}.t.evil-tunnel.example")

# 5) ARP 欺骗：攻击者反复宣称「192.168.1.1（网关）在我这台机器上」
for _ in range(5):
    arp_reply(EVIL_MAC, "192.168.1.1", "192.168.1.10")

with open("sample.pcap", "wb") as f:
    f.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))     # pcap 全局头，链路类型 1 = 以太网
    for ts, fr in frames:
        f.write(struct.pack("<IIII", int(ts), int(ts % 1 * 1e6), len(fr), len(fr)) + fr)
print(f"已写入 sample.pcap，共 {len(frames)} 个包")
```

**第二步：写检测器**。存为 `ids.py`：

```python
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
```

```bash
python3 gen_pcap.py && python3 ids.py sample.pcap
```

我在本机实测的输出：

```text
已写入 sample.pcap，共 934 个包
[ARP 欺骗] 192.168.1.1 原本在 02:00:00:00:00:01，现在 02:00:00:00:00:66 也声称是它
[端口扫描] 192.168.1.66 向 1 台主机的 300 个端口发了 SYN
[SYN 洪水] 192.168.1.20:80 收到 401 个 SYN，只有 0 个完成握手
[DNS 隧道] evil-tunnel.example：48 个长随机子域名，平均熵 4.49，约外传 1500 字节
```

30 次正常网页访问和 30 次普通 DNS 查询都没有触发告警。SYN 洪水那一行是 401 而不是 400，因为扫描时也碰到了 80 端口——这正是规则之间会互相「串味」的一个小例子。用 Wireshark 打开 `sample.pcap`，用过滤器 `tcp.flags == 0x002`、`dns.qry.name contains "evil"`、`arp.duplicate-address-detected` 分别看看每种攻击。

**第三步：分析真实抓包**。把第 43 讲在 pc-a 上抓的 `/tmp/arp.pcap` 拷出来分析（`docker cp pc-a:/tmp/arp.pcap .`），应该报出 ARP 欺骗；再在自己电脑上 `sudo tcpdump -i <网卡> -w mine.pcap` 正常上网 5 分钟，分析一下——如果报了 DNS 隧道，看看是哪个域名，想想它为什么像隧道，应该加进白名单还是调整阈值。

**第四步：写一条 Suricata 特征规则**（需要 Docker，未在本机实测）。存为 `local.rules`：

```text
alert dns any any -> any any (msg:"可疑 DNS 隧道：超长随机子域名"; dns.query; pcre:"/^[a-z2-7]{40,}\./"; threshold:type both, track by_src, count 10, seconds 60; sid:1000001; rev:1;)
alert tcp any any -> $HOME_NET any (msg:"可疑端口扫描"; flags:S,12; threshold:type both, track by_src, count 50, seconds 10; sid:1000002; rev:1;)
```

```bash
mkdir -p out
docker run --rm -v "$PWD":/data jasonish/suricata:latest \
  -r /data/sample.pcap -S /data/local.rules -l /data/out -k none
cat out/fast.log                       # 每条告警一行
```

对比一下：Suricata 规则写的是「长什么样」（Base32 字符集、长度），`ids.py` 写的是「统计上像什么」（熵）。如果攻击者把数据改成十六进制编码，哪一个会漏掉？

**完成标准**

- [ ] `ids.py` 在 `sample.pcap` 上报出四种攻击，且正常流量没有误报
- [ ] 在自己的真实流量上跑过一次，并处理了至少一个误报（加白名单或调阈值，说明理由）
- [ ] 能说清特征检测和行为检测各自的优缺点，以及加密流量下还能看到哪些信息

### 自测题

1. 攻击者把端口扫描放慢到每分钟 1 个端口、持续一整天，本讲的规则还能发现吗？要怎么改？
2. 为什么 IDS 一定要做 TCP 流重组？举一个不重组就会漏报的例子。
3. 全站都是 HTTPS 了，网络层的入侵检测还有意义吗？

**参考答案**

1. 只要统计窗口覆盖整个文件就还能发现（`ids.py` 不分时间窗口）；但实时系统通常只看最近几秒到几分钟，慢扫描会漏掉。改法是增加一个长时间窗口（按小时或天统计每个来源接触过的端口数），或者对「连到从未开放的端口」这类低频事件长期累计。
2. 攻击者可以把一个恶意字节串拆进两个 TCP 段，甚至故意乱序发送。只逐包匹配的话，任何一个包里都找不到完整特征；只有按序号重组成数据流再匹配才能发现。
3. 有。内容看不到，但连接的对象、时间、频率、数据量、DNS 查询、TLS 指纹都还在，足以发现扫描、外传、恶意软件回连等行为；另外内部服务之间仍常有明文协议。企业也会在代理上解密检测，但要权衡隐私和合规。

---

[← 第 43 讲](lecture-43.md) · [第九部分：安全攻防、内核与可编程网络](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l44/) · [第 45 讲 →](lecture-45.md)
