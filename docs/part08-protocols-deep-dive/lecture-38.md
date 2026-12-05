# 第 38 讲：DNS 深度——解析全过程、记录类型与加密 DNS

**实践目标：用 `dig +trace` 亲眼看到一次解析从根服务器一路问到权威服务器；再从零写一个权威 DNS 服务器和一个查询客户端，自己拼报文、自己解析回答。**

**核心问题：输入一个域名后，到底是谁、问了谁、问了几次，才拿到那个 IP？** 第 4 讲讲过 DNS 是「互联网的电话簿」，这一讲把电话簿拆开看。

### 使用场景

- **访问任何网站或 API**：每次新连接前几乎都有一次 DNS 查询，它慢了，所有东西都慢
- **流量调度（GSLB）**：同一个域名，北京用户拿到北京机房的 IP，美国用户拿到美国机房的 IP；CDN 和大模型 API 的就近接入都靠它
- **服务发现**：K8s 里 `my-svc.default.svc.cluster.local` 就是集群内部 DNS（CoreDNS）在回答（第 22 讲）
- **邮件投递**：发邮件前先查对方域名的 MX 记录，知道该把信送到哪台服务器（第 42 讲）
- **验证域名所有权**：申请 HTTPS 证书、接入各种云服务时，让你加一条 TXT 记录

### 交互流程

一次完整的解析涉及四种角色：**你的程序 → 递归解析器 → 根 / 顶级域 / 权威服务器**。

1. 程序调用系统解析函数，先查本机缓存和 `/etc/hosts`
2. 没有命中，就把问题发给**递归解析器**（家里路由器、运营商、8.8.8.8、1.1.1.1，或公司内网 DNS）。这一跳请求里带着「请帮我递归」的标志
3. 递归解析器如果缓存里也没有，就从**根服务器**开始问：「www.example.com 在哪？」根说：「我不知道，但 .com 归这几台管」——这叫**转介（referral）**
4. 再问 **.com 顶级域服务器**，它说：「example.com 归这几台权威服务器管」
5. 最后问 **example.com 的权威服务器**，它给出最终答案和 TTL
6. 递归解析器把答案缓存 TTL 秒，再交给你的程序

关键是：**只有第 2 步是「递归」的，后面全是解析器一步一步「迭代」地问**。根服务器和顶级域服务器从不替你往下问，否则它们扛不住全球的流量。

报文本身很小：12 字节头部（事务 ID、标志、各部分计数）+ 问题 + 回答。默认走 UDP 53；回答超过 512 字节（或 EDNS 协商的大小）时会被截断，客户端改用 TCP 重新问一次。

### 关键机制

**常见记录类型**

| 类型 | 作用 | 例子 |
| --- | --- | --- |
| A / AAAA | 域名 → IPv4 / IPv6 地址 | www → 203.0.113.100 |
| CNAME | 别名，指向另一个域名 | www → mysite.cdn-provider.net |
| NS | 这个域由哪些服务器负责 | example.com → ns1.example.com |
| SOA | 这个域的「户口本」：主服务器、序列号、各种计时 | 区域传送和否定缓存要用 |
| MX | 这个域的邮件送到哪 | example.com → mail.example.com |
| TXT | 任意文本，常用于验证和邮件安全（SPF、DKIM、DMARC） | v=spf1 include:... |
| SRV | 某服务在哪台机器的哪个端口 | SIP、XMPP、部分内部服务发现 |
| HTTPS / SVCB | 一次告诉客户端：支持 HTTP/3、用哪个端口、加密握手需要的参数 | 让浏览器第一次就直接用 QUIC |
| PTR | IP → 域名（反向解析） | 邮件服务器常查，traceroute 显示的名字也来自它 |

**缓存和 TTL**：TTL 决定答案能被缓存多久。TTL 长，解析快、权威服务器压力小，但改 IP 后要等很久才生效；TTL 短，切换快但查询多。所以迁移前常见做法是：提前一两天把 TTL 调到 60 秒，切完再调回去。「域名不存在」也会被缓存，时长由 SOA 记录决定（否定缓存）。

**安全问题与对策**

- **缓存投毒**：DNS 走 UDP，没有握手。攻击者只要抢在真答案之前伪造一个事务 ID 和端口都对得上的回答，解析器就会把假 IP 缓存起来。对策一是随机化事务 ID 和源端口（增加猜中的难度）；对策二是 **DNSSEC**：权威服务器给记录签名，解析器沿着「根 → .com → example.com」逐级验证签名，从而确认答案没被篡改。DNSSEC 只保证**真实性**，不加密
- **隐私**：普通 DNS 是明文，路上任何人都能看到你访问了哪些域名。**DoT**（DNS over TLS，853 端口）、**DoH**（DNS over HTTPS，混在普通 HTTPS 流量里）、**DoQ**（DNS over QUIC）把「你到递归解析器」这一段加密
- **DNS 隧道**：把数据编码进查询的域名里绕过防火墙，这是安全监控要关注异常长、异常多的 DNS 查询的原因

**GSLB 是怎么「就近」的**：权威服务器看到的是递归解析器的 IP，而不是用户的 IP。所以它按解析器位置猜用户位置——如果你用了海外的公共 DNS，可能被分配到海外节点。EDNS Client Subnet 扩展允许解析器把用户所在网段告诉权威服务器，改善这个问题。

### 动手实践

**第一步：看一次完整的迭代解析**

```bash
dig +trace www.example.com        # 依次看到：根(.) → com. → example.com. 的权威服务器 → 最终 A 记录
dig www.example.com               # 再问一次普通查询，看 ANSWER 里的 TTL
dig www.example.com               # 马上再问一次，TTL 变小了：答案来自解析器缓存
```

**第二步：认识各种记录**

```bash
dig example.com NS +short
dig example.com SOA +short
dig gmail.com MX +short
dig google.com TXT +short         # 能看到 SPF 记录
dig cloudflare.com HTTPS          # 看 alpn="h3,h2"：DNS 里就告诉了你可以直接用 HTTP/3
dig -x 8.8.8.8 +short             # 反向解析
dig example.com DNSKEY +dnssec    # 看 DNSSEC 公钥和签名（RRSIG）
```

**第三步：自己写一个权威 DNS 服务器**。存为 `dns_server.py`：

```python
# 极简「权威 DNS 服务器」：只认识 lab.test 这个域，回答 A 记录；其余域名回答「不存在」（NXDOMAIN）
# 用法：python3 dns_server.py   （监听 UDP 5353，避免和系统的 53 端口冲突）
import socket, struct

ZONE = {"www.lab.test": "203.0.113.100", "api.lab.test": "203.0.113.101"}
TTL = 60

def parse_name(data, off):
    labels = []
    while data[off]:
        n = data[off]
        labels.append(data[off + 1: off + 1 + n].decode())
        off += n + 1
    return ".".join(labels), off + 1

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", 5353))
print("DNS 服务器监听 UDP 5353，负责 lab.test")
while True:
    data, addr = sock.recvfrom(512)
    tid, flags = struct.unpack("!HH", data[:4])
    name, end = parse_name(data, 12)
    qtype, qclass = struct.unpack("!HH", data[end:end + 4])
    question = data[12:end + 4]
    ip = ZONE.get(name.lower()) if qtype == 1 else None
    rcode = 0 if ip else 3                                   # 0 = 成功，3 = 域名不存在
    header = struct.pack("!HHHHHH", tid, 0x8400 | rcode, 1, 1 if ip else 0, 0, 0)   # 0x8400：这是回答，且我是权威
    answer = b""
    if ip:   # 0xC00C 是「压缩指针」：名字和问题部分的第 12 字节处相同，不用再写一遍
        answer = struct.pack("!HHHIH", 0xC00C, 1, 1, TTL, 4) + socket.inet_aton(ip)
    sock.sendto(header + question + answer, addr)
    print(f"{addr[0]} 问 {name}（类型 {qtype}）→ {ip or 'NXDOMAIN'}")
```

**第四步：自己写一个查询客户端**。存为 `dns_query.py`：

```python
# 手写 DNS 查询：自己拼出查询报文、发 UDP、解析回答，和 dig 做的事一样
# 用法：python3 dns_query.py <域名> [DNS 服务器] [端口]
import random, socket, struct, sys, time

name = sys.argv[1] if len(sys.argv) > 1 else "www.lab.test"
server = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
port = int(sys.argv[3]) if len(sys.argv) > 3 else 5353

tid = random.randint(0, 65535)                                  # 事务 ID：用来把回答和问题对上
header = struct.pack("!HHHHHH", tid, 0x0100, 1, 0, 0, 0)        # 0x0100：请求递归
qname = b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0"
query = header + qname + struct.pack("!HH", 1, 1)               # 类型 A，类别 IN

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(3)
t = time.perf_counter()
s.sendto(query, (server, port))
data, _ = s.recvfrom(512)
ms = (time.perf_counter() - t) * 1000

rid, flags, qd, an, ns, ar = struct.unpack("!HHHHHH", data[:12])
assert rid == tid, "事务 ID 对不上，可能是伪造的回答"
print(f"查询 {name}，用时 {ms:.1f} ms，返回码 {flags & 0xF}（0=成功，3=不存在），权威回答：{bool(flags & 0x0400)}")
off = 12 + len(qname) + 4                                       # 跳过问题部分
for _ in range(an):
    if data[off] & 0xC0 == 0xC0:                                # 压缩指针，占 2 字节
        off += 2
    else:
        while data[off]:
            off += data[off] + 1
        off += 1
    rtype, rclass, ttl, rdlen = struct.unpack("!HHIH", data[off:off + 10])
    rdata = data[off + 10: off + 10 + rdlen]
    if rtype == 1:
        print(f"  A 记录：{socket.inet_ntoa(rdata)}，TTL {ttl} 秒")
    off += 10 + rdlen
```

运行与对照：

```bash
python3 dns_server.py &
python3 dns_query.py www.lab.test          # 我实测：返回码 0，权威回答 True，A 记录 203.0.113.100，TTL 60 秒
python3 dns_query.py nope.lab.test         # 我实测：返回码 3（NXDOMAIN）
dig @127.0.0.1 -p 5353 www.lab.test        # 用真正的 dig 问你的服务器，看 flags 里的 aa（权威）
python3 dns_query.py www.example.com 8.8.8.8 53   # 用你的客户端去问公共 DNS
```

**第五步：抓包**。`sudo tcpdump -i lo -nn -X udp port 5353`，对照第三步代码，找出事务 ID、标志位 `0x8400` 和压缩指针 `c00c`。

**完成标准**

- [ ] 能对着 `dig +trace` 的输出说出每一段是谁在回答
- [ ] 观察到 TTL 随缓存递减
- [ ] 用 dig 和你的客户端都从你的服务器拿到了正确答案
- [ ] 在抓包的十六进制里找到事务 ID 和压缩指针

### 自测题

1. 把网站迁到新 IP 后，部分用户几个小时都还在访问旧 IP，为什么？下次该怎么做？
2. DNSSEC 和 DoH 各解决什么问题？能互相替代吗？
3. 为什么 CDN 调度有时会把国内用户分到海外节点？

**参考答案**

1. 旧记录还在各级递归解析器和客户端的缓存里，要等 TTL 到期。下次提前把 TTL 调小，等旧 TTL 过完再切换，并让旧 IP 继续服务一段时间。
2. DNSSEC 保证答案是权威服务器签发的、没被篡改（真实性），但不加密；DoH 加密你到递归解析器的这一段（隐私），但不能证明解析器拿到的答案本身是真的。两者互补，不能替代。
3. 权威 DNS 按递归解析器的位置判断用户位置。用户用了海外的公共 DNS，又没有开启 EDNS Client Subnet，就会被当成海外用户。

---

[← 第 37 讲](lecture-37.md) · [第八部分：协议原理深入](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l38/) · [第 39 讲 →](lecture-39.md)
