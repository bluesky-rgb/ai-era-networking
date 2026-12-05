# 第 16 讲：内网穿透（二）——UDP 打洞与 NAT 类型

**实践目标：让两个各自躲在 NAT 后面的电脑不经中继、直接互发 UDP 包；再把其中一个 NAT 改成「对称型」，亲眼看到打洞失败，并说清原因。**

**核心问题：两台都没有公网 IP 的机器，怎么直接连上？** 让双方同时向对方的公网地址发包：每个发出的包都会在自家 NAT 上留下一条「允许回包」的记录，等对方的包到达时，就被当成回包放行了。

### 核心概念

**打洞的三步**：

1. 双方各自向一个公网「介绍人」发包（标准协议叫 STUN），介绍人看到的就是他们在 NAT 之后的公网 IP:端口
2. 介绍人把双方的公网地址互相告知
3. 双方用**同一个本地端口**不停向对方公网地址发包，直到收到对方的包

**能不能打洞，取决于 NAT 的两个行为**：映射（同一个内网端口去不同目的地，对外端口变不变）和过滤（允许谁的包进来）。

| 传统叫法 | 映射 | 过滤 | 打洞 |
| --- | --- | --- | --- |
| 全锥型 | 不变 | 任何人都能进 | 容易 |
| 受限锥型 | 不变 | 只放行发过包的 IP | 可以 |
| 端口受限锥型 | 不变 | 只放行发过包的 IP:端口 | 可以（Linux 默认的 MASQUERADE 就是这种表现） |
| 对称型 | 每个目的地换一个端口 | 只放行发过包的 IP:端口 | 很难；介绍人看到的端口对对方没用 |

**打不通怎么办**：退回中继（标准协议叫 TURN，Tailscale 里叫 DERP）。实际产品的做法都是「先试直连，打不通就走中继」，WebRTC 把这套流程叫 ICE。

**保持活着**：NAT 里的 UDP 记录一般几十秒到几分钟没有流量就会删除，所以要定期发保活包；WireGuard 的 PersistentKeepalive = 25 就是为了这个。

### 类比：两栋楼的传达室

两栋楼的传达室都只放行「回信」。一个共同朋友告诉双方对方的楼号和房号，于是两人同时给对方寄信。传达室记下了「我们有人给对方寄过信」，对方的来信就被当成回信放进来了。对称型 NAT 就是每寄一封信都换一个房号，朋友传达的房号就不灵了。

### 和 AI 的关系

- Tailscale 一类工具被大量用来把分散在家里、办公室、云上的 GPU 机器连成一张网，核心就是这一讲的打洞
- 分布式推理、端侧与云协同时，能不能直连直接决定延迟和中继成本

### 动手实践

**介绍人**放在 vps 上，存为 `rendezvous.py`：

```python
# UDP 打洞的「介绍人」服务器（放在公网）：记下每个 peer 在公网上被看到的地址，再互相告知
import socket

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", 3478))
print("介绍人已启动：UDP 3478")
peers = {}   # 房间名 -> 第一个到达的 peer 的公网地址

while True:
    data, addr = sock.recvfrom(1024)
    room = data.decode().strip()
    print(f"{room}：收到来自 {addr[0]}:{addr[1]} 的登记")   # 这就是 NAT 之后的公网地址
    if room in peers and peers[room] != addr:
        other = peers.pop(room)
        sock.sendto(f"{addr[0]} {addr[1]}".encode(), other)   # 把对方地址告诉双方
        sock.sendto(f"{other[0]} {other[1]}".encode(), addr)
        print(f"{room}：已介绍 {other} <-> {addr}")
    else:
        peers[room] = addr
```

**两个 peer** 分别放在 pc-a 和 pc-b 上，存为 `peer.py`：

```python
# UDP 打洞的 peer：先向介绍人登记，拿到对方的公网地址后互相「打洞」，然后直接通信
# 用法：python3 peer.py <介绍人 IP> <房间名> <我的名字>
import socket, sys, time

server, room, me = sys.argv[1], sys.argv[2], sys.argv[3]
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", 40000 if len(sys.argv) < 5 else int(sys.argv[4])))
sock.sendto(room.encode(), (server, 3478))
ip, port = sock.recvfrom(1024)[0].decode().split()
other = (ip, int(port))
print(f"介绍人说：对方的公网地址是 {ip}:{port}，开始打洞")

sock.settimeout(1)
got = 0
for i in range(10):
    sock.sendto(f"来自 {me} 的第 {i} 个包".encode(), other)   # 向外发包，在自家 NAT 上「打开」一个口子
    try:
        while True:
            data, addr = sock.recvfrom(1024)
            print(f"  收到 {addr[0]}:{addr[1]}：{data.decode()}")
            got += 1
    except socket.timeout:
        pass
print("打洞成功，可以直接通信" if got else "没收到对方的包，打洞失败（可能是对称型 NAT）")
```

我在本机用回环地址跑通过这三个脚本。在实验底座上跑：

**第一步：正常打洞**。开三个终端，后两条尽量在 10 秒内先后运行：

```bash
docker cp rendezvous.py vps:/ && docker cp peer.py pc-a:/ && docker cp peer.py pc-b:/
docker exec -it vps python3 /rendezvous.py                    # 终端 A
docker exec -it pc-a python3 /peer.py 203.0.113.100 room1 A   # 终端 B
docker exec -it pc-b python3 /peer.py 203.0.113.100 room1 B   # 终端 C
docker exec gw-a conntrack -L -p udp                         # 看 gw-a 为这次打洞记下的记录
```

**第二步：把 gw-b 变成对称型 NAT**。`--random-fully` 让每条新连接都随机选对外端口：

```bash
docker exec gw-b iptables -t nat -D POSTROUTING -o eth0 -j MASQUERADE
docker exec gw-b iptables -t nat -A POSTROUTING -o eth0 -j MASQUERADE --random-fully
# 用新房间名 room2 重复第一步的终端 B、C

# 做完恢复
docker exec gw-b iptables -t nat -D POSTROUTING -o eth0 -j MASQUERADE --random-fully
docker exec gw-b iptables -t nat -A POSTROUTING -o eth0 -j MASQUERADE
```

**第三步：给失败的情况配上兜底**。设计（不必写代码）：打洞失败后怎么自动切换到第 15 讲的中继？两边各要做什么？

**完成标准**

- [ ] 第一步两边都打印「打洞成功」，并解释介绍人看到的端口为什么恰好还是 40000
- [ ] 第二步打洞失败，并对照介绍人日志和 conntrack 输出，说出失败发生在哪一台 NAT 上
- [ ] 画出「先直连、失败走中继」的流程图

### 自测题

1. 为什么 peer 必须用同一个本地端口去连介绍人和对方？
2. 一方是全锥型、另一方是对称型，能打通吗？
3. 为什么 TCP 打洞比 UDP 难得多？

**参考答案**

1. 介绍人看到的是这个端口在 NAT 上的映射，换了本地端口就会得到另一个映射，告诉对方的地址就作废了。
2. 通常能：对称型一方先向全锥型一方发包，全锥型一方对任何来源都放行，收到后按来源地址回复即可。
3. TCP 有握手状态，双方要在很窄的时间窗口内同时发 SYN；很多 NAT 和防火墙也会拒绝「没有先见过 SYN 的入站 SYN」。

---

[← 第 15 讲](lecture-15.md) · [第五部分：复杂网络场景](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l16/) · [第 17 讲 →](lecture-17.md)
