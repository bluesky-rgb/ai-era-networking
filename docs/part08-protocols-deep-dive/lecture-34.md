# 第 34 讲：TCP 深度解析

**实践目标：亲眼看到一条 TCP 连接从 LISTEN 到 TIME\_WAIT 的完整状态变化；在抓包里对上每一个序号和确认号；实时读出内核里的拥塞窗口，对比 Reno、CUBIC、BBR 三种算法遇到丢包时的不同反应。**

**核心问题：TCP 是怎么在一个会丢包、会乱序、会拥堵的网络上，造出一条「可靠、有序、不会把网络撑爆」的字节流的？** 靠四套机制配合：序号与确认保证不丢不乱，状态机管理连接的建立和拆除，流量控制防止发得比对方收得快，拥塞控制防止发得比网络承受得快。

### 使用场景

几乎所有「一个字节都不能错」的通信：网页（HTTP/1.1、2）、数据库连接、文件传输、SSH、邮件、MQTT、大模型 API 调用。不适合它的是「宁可丢也不能等」的实时音视频（第 33 讲）和需要绕开内核的 RDMA（第 9 讲）。

### 交互流程

一条连接的一生分三段（下方时序图）：

1. **三次握手**：客户端发 SYN（带上自己随机选的初始序号 x）；服务器回 SYN+ACK（自己的初始序号 y，确认号 x+1）；客户端回 ACK（确认号 y+1）。三次是为了让双方都确认「对方收得到我的序号」，并拒绝网络里残留的旧 SYN
2. **数据传输**：序号按字节编号；确认号表示「这之前的字节我都收到了，下一个要这个」（累计确认）
3. **四次挥手**：主动关闭方发 FIN，对方回 ACK（此时对方进入 CLOSE\_WAIT，还可以继续发数据）；对方也发完后发 FIN，主动方回 ACK 并进入 TIME\_WAIT，等待 2 倍最长报文寿命（Linux 上是 60 秒）才彻底释放

```mermaid
sequenceDiagram
  participant C as 客户端
  participant S as 服务器
  Note over S: LISTEN
  C->>S: SYN seq=x
  Note over C: SYN_SENT
  S->>C: SYN+ACK seq=y ack=x+1
  Note over S: SYN_RECV
  C->>S: ACK ack=y+1
  Note over C,S: ESTABLISHED
  C->>S: 数据
  S->>C: ACK
  C->>S: FIN
  Note over C: FIN_WAIT_1
  S->>C: ACK
  Note over S: CLOSE_WAIT（还可以继续发数据）
  Note over C: FIN_WAIT_2
  S->>C: FIN
  Note over S: LAST_ACK
  C->>S: ACK
  Note over C: TIME_WAIT（等待 2 倍最长报文寿命）
  Note over S: CLOSED
```

两侧的灰字是每发出或收到一个报文后所处的状态，和动手实践第一步脚本打印的状态一一对应。

### 关键机制

**状态机里最常见的三个「病症」**：

| 现象 | 意味着 | 常见处理 |
| --- | --- | --- |
| 大量 TIME\_WAIT | 本机是主动关闭方，且频繁短连接（常见于代理、爬虫、客户端） | 改用长连接和连接池（第 14 讲） |
| 大量 CLOSE\_WAIT | 对方已关闭，而本机程序迟迟不调用 close() | 几乎总是程序缺陷，要改代码 |
| 大量 SYN\_RECV | 有人只发 SYN 不完成握手（SYN 洪水攻击） | SYN Cookies、调大队列、上游清洗 |

**流量控制（接收窗口）**：接收方在每个 ACK 里告诉发送方「我还能收多少」。单条连接的吞吐上限是「窗口 ÷ RTT」，所以长距离高带宽链路需要很大的窗口：窗口至少要等于**带宽时延积（BDP）**。例如 1 Gbit/s、RTT 100 ms 的链路，BDP = 1 Gbit/s × 0.1 s = 12.5 MB。

**重传**：

- **超时重传**：等不到确认就重发；等待时间（RTO）根据测到的 RTT 及其波动动态计算，每次超时后翻倍
- **快速重传**：连续收到 3 个重复的 ACK，说明中间丢了一个包而后面的到了，不等超时立刻重发
- **SACK（选择性确认）**：接收方告诉发送方「哪几段收到了」，只重传真正丢的部分（对照第 12 讲的选择性重传）

**拥塞控制的演进**：

| 算法 | 怎么判断拥塞 | 怎么调窗口 | 用在哪 |
| --- | --- | --- | --- |
| Reno | 丢包 | 慢启动翻倍；之后每个 RTT 加 1；丢包减半（加法增、乘法减） | 教科书基线 |
| CUBIC | 丢包 | 窗口按三次曲线恢复，在高带宽长距离下比 Reno 恢复得快 | Linux、Windows 等的长期默认 |
| BBR | 测量瓶颈带宽和最小 RTT，建模 | 按测到的带宽控制发送速率，不把偶发丢包当成拥塞 | Google 等的服务器、长距离有丢包的链路 |
| DCTCP | 交换机打的 ECN 标记比例 | 按标记比例温和地减速 | 数据中心内部（思路和第 10 讲的 DCQCN 相同） |

**其他你会遇到的机制**：Nagle 算法与延迟确认（第 14 讲的 40 毫秒陷阱）、MSS 与 MTU（第 17、23 讲）、Keepalive（长时间无数据时探测对方是否还在）、TCP Fast Open（在 SYN 里就携带数据）。

### 演进：TCP 改不动的地方

TCP 实现在操作系统内核里，而且网络中间的大量设备（防火墙、NAT、负载均衡）都会读甚至改 TCP 头部，导致新功能很难推广（这种现象叫「僵化」）。再加上握手要额外的往返、一个包丢了会卡住整条连接（队头阻塞），这些就是第 36 讲 QUIC 要解决的问题。

### 动手实践

**第一步：看状态机**。存为 `tcp_states.py`（在 Linux、WSL2 或任意 netlab 容器里运行）：

```python
# 观察一条 TCP 连接的状态变化：读 Linux 的 /proc/net/tcp，看握手、关闭过程中两端各处于什么状态
# 不需要 root；在 Linux（或 Docker 容器、WSL2）里运行。macOS 没有 /proc，可用 netstat -an 代替观察
import socket, time

STATES = {1: "ESTABLISHED", 2: "SYN_SENT", 3: "SYN_RECV", 4: "FIN_WAIT1", 5: "FIN_WAIT2",
          6: "TIME_WAIT", 7: "CLOSE", 8: "CLOSE_WAIT", 9: "LAST_ACK", 10: "LISTEN", 11: "CLOSING"}
PORT = 45678

def show(step):
    rows = []
    for line in open("/proc/net/tcp").readlines()[1:]:
        f = line.split()
        lport, rport = int(f[1].split(":")[1], 16), int(f[2].split(":")[1], 16)
        if PORT in (lport, rport):
            who = "服务端" if lport == PORT else "客户端"
            rows.append(f"{who}（本地端口 {lport}）: {STATES[int(f[3], 16)]}")
    print(f"\n【{step}】")
    for r in sorted(rows):
        print("   ", r)

srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", PORT)); srv.listen()
show("1. 服务端 listen() 之后")

cli = socket.create_connection(("127.0.0.1", PORT))   # 内核完成三次握手
conn, _ = srv.accept()
show("2. 三次握手完成")

cli.close(); time.sleep(0.2)                           # 客户端先关：发 FIN
show("3. 客户端先 close()：它发了 FIN，服务端回了 ACK")

conn.close(); time.sleep(0.2)                          # 服务端也关：发 FIN
show("4. 服务端也 close()：主动关闭的一方进入 TIME_WAIT")
srv.close()
```

我跑出的输出：握手后双方都是 ESTABLISHED；客户端先关后，客户端 FIN\_WAIT2、服务端 CLOSE\_WAIT；服务端也关后，只剩客户端停在 TIME\_WAIT。

**第二步：抓包对序号**。在第 15 讲的实验底座里（`-S` 显示绝对序号）：

```bash
docker exec -d vps python3 -m http.server 80
docker exec vps tcpdump -ni eth0 -S -c 12 tcp port 80      # 终端 A
docker exec pc-a curl -s -o /dev/null http://203.0.113.100/   # 终端 B
```

在输出里找到 `[S]`、`[S.]`、`[.]`、`[P.]`、`[F.]` 这些标志（分别是 SYN、SYN+ACK、ACK、带数据、FIN），并验证：服务器回的确认号 = 客户端初始序号 + 1。

**第三步：看拥塞窗口**。存为 `cwnd.py`：

```python
# 实时观察 TCP 拥塞窗口（cwnd）：边发数据边用 TCP_INFO 读内核里这条连接的状态
# 用法：python3 cwnd.py <服务器IP> <端口> [拥塞控制算法，如 reno / cubic / bbr]
#       服务器端用 iperf3 -s 即可（默认端口 5201）
# 只能在 Linux 上运行（TCP_INFO 是 Linux 接口）
import socket, struct, sys, time

host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 5201
s = socket.socket()
if len(sys.argv) > 3:                    # 只对这一条连接换算法，不影响系统设置（内核里要有这个算法）
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_CONGESTION, sys.argv[3].encode())
s.connect((host, port))
algo = s.getsockopt(socket.IPPROTO_TCP, socket.TCP_CONGESTION, 16).rstrip(b"\0").decode()
print(f"拥塞控制算法：{algo}")
print(f"{'时间':>6} {'cwnd（包）':>10} {'ssthresh':>10} {'RTT(ms)':>8} {'累计重传':>8} {'已发送(MB)':>10}")
chunk, sent, start, last = b"x" * 65536, 0, time.time(), 0
while time.time() - start < 5:
    try:
        sent += s.send(chunk)
    except BrokenPipeError:
        break
    now = time.time() - start
    if now - last >= 0.25:
        last = now
        info = struct.unpack("8B24I", s.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 104))
        u = info[8:]                     # 前 8 个字节是状态标志，之后是一串 32 位整数
        rtt, ssthresh, cwnd, retrans = u[15] / 1000, u[17], u[18], u[23]
        ssthresh = "∞" if ssthresh > 1_000_000 else ssthresh   # 还没发生过丢包时是一个极大值
        print(f"{now:6.2f} {cwnd:>10} {ssthresh:>10} {rtt:>8.2f} {retrans:>8} {sent / 1e6:>10.1f}")
s.close()
```

我在本机回环上跑通过，分别指定 reno、cubic、bbr 都能切换成功。回环没有真实的延迟和丢包，要看出差别请在实验底座里做：

```bash
docker cp cwnd.py pc-a:/
docker exec -d vps iperf3 -s
docker exec gw-a apk add -q iproute2-tc
docker exec gw-a tc qdisc add dev eth0 root netem delay 40ms loss 1%
for a in reno cubic bbr; do docker exec pc-a python3 /cwnd.py 203.0.113.100 5201 $a; done
docker exec gw-a tc qdisc del dev eth0 root
```

容器里能用哪些算法，取决于宿主机内核，可以用 `docker exec pc-a cat /proc/sys/net/ipv4/tcp_available_congestion_control` 查看。

**完成标准**

- [ ] 说出第一步里为什么是客户端停在 TIME\_WAIT，如果改成服务端先关会怎样（自己改代码验证）
- [ ] 在抓包里算出一次 HTTP 请求各有多少字节，并用序号的变化印证
- [ ] 对比三种算法在 40 ms + 1% 丢包下的发送量和 cwnd 变化，说明 BBR 为什么在这种链路上占优势
- [ ] 算出：要在 RTT 150 ms 的跨洋链路上跑满 10 Gbit/s，接收窗口至少要多大

### 自测题

1. 为什么握手是三次而不是两次？
2. TIME\_WAIT 为什么要等那么久？直接释放会有什么问题？
3. 服务器上发现上万个 CLOSE\_WAIT，你先查什么？

**参考答案**

1. 两次只能让服务器确认客户端的序号，客户端来不及确认服务器的；而且网络里延迟到达的旧 SYN 会让服务器白白建立连接。
2. 一是确保最后一个 ACK 丢了时，能应答对方重发的 FIN；二是让这条连接在网络里的残留包全部消失，以免混进下一条用同样端口的新连接。
3. 先查程序：哪个进程持有这些连接（`ss -tanp state close-wait`），它的代码在对方关闭后有没有调用 close()。

---

[← 第 33 讲](../extra-streaming/lecture-33.md) · [第八部分：协议原理深入](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l34/) · [第 35 讲 →](lecture-35.md)
