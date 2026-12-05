# 第 31 讲：网络探测（二）——主机发现与端口扫描

**实践目标：用自己写的脚本找出一个局域网里有哪些在线主机，再扫描它们开了哪些端口、跑的是什么服务；亲手做出 open、closed、filtered 三种状态，并用 nmap 核对。只在自己的实验网络里做。**

**核心问题：接手一张没有文档的网络，怎么搞清楚上面有什么？攻击者又是怎么找到突破口的？** 两者用的是同一套方法：先发现主机，再探测端口，最后识别服务。学会它，既能做资产盘点，也能从攻击者视角检查自己的暴露面。

**重要**：未经授权扫描他人的网络，在很多国家和地区可能违法，也会触发对方的安全告警。本讲所有练习只针对你自己搭的实验容器。

### 核心概念

**主机发现**：

- 同一网段：用 **ARP** 最可靠。发包前系统必须先用 ARP 问到对方的 MAC，而主机防火墙一般不拦 ARP
- 跨网段：只能靠 ping、或者向常见端口发 TCP 包看有没有回应；对方屏蔽了 ICMP 就可能漏掉

**端口的三种状态**：

| 状态 | 对方怎么回应 | 说明 |
| --- | --- | --- |
| open | 完成 TCP 握手 | 有程序在监听 |
| closed | 回 RST | 主机在，端口没开 |
| filtered | 什么都不回（超时） | 被防火墙静默丢弃 |

**扫描方式**：完整连接扫描（普通程序就能做，对方日志里留下连接记录）；SYN 扫描（只发第一个握手包，需要 root，更快、更隐蔽）；UDP 扫描（慢且不准，因为 UDP 没有握手）。服务识别靠「横幅」：很多服务一连上就报出自己的名字和版本。

### 类比：挂号信和敲门

主机发现像在小区里挨家按门铃看谁在家；端口扫描像对一家的每一扇窗户敲一下：有人应声是 open，里面喝一声「这扇不开」是 closed，一点动静都没有是 filtered。

### 和 AI 的关系

- 很多模型推理服务、向量数据库、Notebook 服务默认监听在所有网卡上且没有密码，定期用扫描检查自己的暴露面是必要的安全习惯
- AI Agent 如果能执行网络命令，也就具备了扫描能力，需要用第 21 讲的方法限制它能访问的范围

### 动手实践

**第一步：主机发现脚本**。存为 `discover.py`（不需要 root）：

```python
# 局域网主机发现：向网段里每个地址发一个 UDP 包，逼系统先做 ARP 查询，再读 ARP 表看谁回应了
# 原理：同一网段内发包前必须先用 ARP 问到对方的 MAC，能回 ARP 的就是在线的主机（防火墙挡不住 ARP）
# 用法：python3 discover.py 192.168.10.0/24
import ipaddress, socket, sys, time

net = ipaddress.ip_network(sys.argv[1] if len(sys.argv) > 1 else "192.168.10.0/24", strict=False)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
for ip in net.hosts():
    try:
        s.sendto(b"", (str(ip), 9))            # 端口 9（discard），内容不重要，目的是触发 ARP
    except OSError:
        pass
time.sleep(3)                                  # 等 ARP 回应

print(f"{'IP 地址':16} {'MAC 地址':18} 网卡")
found = 0
for line in open("/proc/net/arp").readlines()[1:]:
    ip, _, flags, mac, _, dev = line.split()
    if flags != "0x0" and ipaddress.ip_address(ip) in net:   # 0x0 表示 ARP 没有得到回应
        print(f"{ip:16} {mac:18} {dev}")
        found += 1
print(f"{net} 中发现 {found} 台在线主机（不含本机）")
```

**第二步：端口扫描脚本**。存为 `scan.py`：

```python
# 并发 TCP 端口扫描 + 抓取服务「横幅」，原理和 nmap 的 -sT（完整连接扫描）相同
# 只扫描你自己拥有或明确获得授权的机器！
# 用法：python3 scan.py <目标> [起始端口-结束端口]
import asyncio, sys, time

host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
lo, hi = map(int, (sys.argv[2] if len(sys.argv) > 2 else "1-1024").split("-"))
limit = asyncio.Semaphore(500)                 # 同时最多 500 个连接，太多会被当成攻击或耗尽资源

async def probe(port):
    async with limit:
        try:
            r, w = await asyncio.wait_for(asyncio.open_connection(host, port), 1)
        except asyncio.TimeoutError:
            return port, "filtered", ""         # 没有任何回应：多半被防火墙静默丢弃
        except ConnectionRefusedError:
            return port, "closed", ""           # 对方回了 RST：主机在，但端口没开
        except OSError:
            return port, "filtered", ""
        banner = ""
        try:                                    # 有的服务一连上就自报家门（SSH、SMTP）；HTTP 要先问一句
            w.write(b"HEAD / HTTP/1.0\r\n\r\n")
            await w.drain()
            banner = (await asyncio.wait_for(r.read(200), 1)).decode(errors="replace").splitlines()[0]
        except Exception:
            pass
        w.close()
        return port, "open", banner

async def main():
    t = time.perf_counter()
    results = await asyncio.gather(*(probe(p) for p in range(lo, hi + 1)))
    counts = {"open": 0, "closed": 0, "filtered": 0}
    for port, state, banner in results:
        counts[state] += 1
        if state == "open":
            print(f"{port:>5}/tcp  open  {banner}")
    print(f"扫描 {host} 的 {hi - lo + 1} 个端口用时 {time.perf_counter() - t:.1f} 秒：{counts}")

asyncio.run(main())
```

这两个脚本我都在本机跑过：主机发现找到了我所在网段的网关；端口扫描 0.6 秒扫完 9000 个端口，找到了我开的网站并读出了「HTTP/1.0 200 OK」。

**第三步：在实验底座里扫**：

```bash
for c in pc-a pc-b; do docker cp discover.py $c:/ && docker cp scan.py $c:/; done
docker exec -d vps python3 -m http.server 80
docker exec -d vps python3 -m http.server 8000

docker exec pc-a python3 /discover.py 192.168.10.0/24     # lan-a 里有谁
docker exec pc-b python3 /scan.py 203.0.113.100 1-10000   # vps 开了哪些端口

# 做出 filtered：让 gw-b 静默丢弃发到自己 22 端口的包
docker exec gw-b iptables -A INPUT -i eth0 -p tcp --dport 22 -j DROP
docker exec pc-a python3 /scan.py 203.0.113.20 1-100     # 22 应为 filtered，其余为 closed
docker exec gw-b iptables -D INPUT -i eth0 -p tcp --dport 22 -j DROP
```

**第四步：用 nmap 核对**（pc-b 经 NAT 能上网安装）：

```bash
docker exec pc-b apk add -q nmap
docker exec pc-b nmap -sS -p 1-10000 203.0.113.100   # SYN 扫描
docker exec pc-b nmap -sV -p 80,8000 203.0.113.100   # 识别服务和版本
docker exec pc-a apk add -q nmap
docker exec pc-a nmap -sn 192.168.10.0/24            # 只发现主机，不扫端口
```

**第五步：站在防守方**。在 vps 上抓 SYN 包，再让 pc-b 重新扫一次，看看扫描在对方眼里长什么样：

```bash
docker exec vps tcpdump -ni eth0 -c 30 "tcp[tcpflags] & tcp-syn != 0 and tcp[tcpflags] & tcp-ack == 0"
```

**完成标准**

- [ ] discover.py 在 lan-a 里发现了 gw-a（以及第 28 讲加的 pc-a2，如果还在）
- [ ] 自己的脚本和 nmap 对 vps 的扫描结果一致，并说出 nmap -sV 多告诉了你什么
- [ ] 做出了 filtered 和 closed 两种状态，并解释为什么扫 filtered 端口更慢
- [ ] 给 scan.py 加一个「速率限制」参数，并解释为什么真实的资产盘点要限速

### 自测题

1. 为什么在同一网段里，就算对方屏蔽了 ping，ARP 仍能发现它？
2. 防火墙对不允许的端口，是回 RST（reject）好还是静默丢弃（drop）好？
3. 一台服务器上的模型服务只想给本机用，应该怎么配置才不会被扫到？

**参考答案**

1. 对方想在网络上通信，就必须回应 ARP，否则连网关也找不到它。
2. 各有取舍：drop 让扫描变慢、暴露信息少；reject 让正常用户的错误立刻失败，排障更容易。内网常用 reject，面向公网常用 drop。
3. 让它只监听 127.0.0.1，而不是 0.0.0.0；再加上防火墙和身份验证。

---

[← 第 30 讲](lecture-30.md) · [第七部分：路由进阶与网络探测](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l31/) · [第 32 讲 →](lecture-32.md)
