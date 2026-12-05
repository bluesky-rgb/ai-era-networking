# 第 45 讲：Linux 网络栈内部与性能调优

**实践目标：画出一个包从网线到应用程序的完整路径，知道每一段在哪里会丢包、用哪个计数器看；再亲手制造一次「接收缓冲区溢出」，验证一个反直觉的结论——加大缓冲区能吸收突发，却救不了持续超载。**

**核心问题：`ping` 通、带宽也够，为什么应用还是在丢包、吞吐上不去？** 很多时候答案藏在主机内部：包已经到了网卡，却在内核的某个队列里被扔掉了。

### 使用场景

- **高吞吐服务**：推理网关、日志采集、视频转发每秒要处理几十万个包，默认参数下内核本身就会成为瓶颈
- **「网络没问题，但就是丢」**：交换机、链路都查过了没有丢包，最后发现是主机上 UDP 接收缓冲区满了、软中断只用了一个 CPU、TCP 的全连接队列溢出
- **AI 训练和存储节点**：100G/400G 网卡上，普通内核协议栈处理不过来，于是有了 RDMA（第 9 讲）、DPDK、AF\_XDP 这些绕过内核的方案——知道内核协议栈慢在哪，才明白它们在省什么

### 交互流程

**接收路径（从网线到 `recv()`）**

1. **网卡**收到帧，校验后通过 DMA 直接写进内存里的**接收环形缓冲区（RX ring）**。环满了 → 丢，计数器在 `ethtool -S` 的 `rx_missed` / `rx_no_buffer` 之类
2. 网卡发**硬中断**通知 CPU。为了不被中断淹没，内核只在第一次响应中断，然后关掉中断、进入 **NAPI 轮询**模式，在软中断里一次批量收一批包
3. **软中断**每轮有预算（`net.core.netdev_budget`，默认 300 个包）。预算用完还没收完，就记一次「squeezed」，下轮再来。包多 CPU 忙不过来时，`/proc/net/softnet_stat` 的 dropped / squeezed 会涨
4. **GRO** 把同一条流的多个小包合并成一个大包，减少后续处理次数
5. 进入**协议栈**：netfilter（防火墙、NAT、conntrack，第 21 讲）、路由判断、IP、TCP/UDP 处理
6. 放进 **socket 接收缓冲区**。满了 → 丢，UDP 记在 `Udp RcvbufErrors`，TCP 则通过缩小接收窗口让对方慢下来（第 34 讲）
7. 应用调用 `recv()` 从缓冲区拷走数据

**发送路径**

1. 应用 `send()` 把数据拷进 **socket 发送缓冲区**
2. TCP 按拥塞窗口和对方窗口切段；**TSO / GSO** 让协议栈先交出一个大段，留给网卡或最后一刻再切
3. 进入**排队规则（qdisc）**：`fq`、`fq_codel` 等决定先发谁、怎么限速（第 34 讲 BBR 推荐配 `fq`）；队列满了 → 丢，看 `tc -s qdisc`
4. 网卡驱动把包放进**发送环（TX ring）**，网卡 DMA 读走后发到线上

**多核扩展**：一块网卡只有一个队列时，所有包都由一个 CPU 处理。**RSS**（网卡硬件按五元组哈希分到多个队列，每个队列的中断绑到不同 CPU）、**RPS**（软件版 RSS）、**RFS**（把包送到正在运行那个应用线程的 CPU）都是为了把负载摊开，同时保证同一条流总在同一个 CPU 上，不乱序。

### 关键机制

**在哪里丢、看什么计数器、怎么调**

| 位置 | 丢包时看什么 | 常见调整 |
| --- | --- | --- |
| 网卡接收环 | `ethtool -S eth0` 里的 missed / no\_buffer / fifo | `ethtool -G eth0 rx 4096` 加大环；`ethtool -L` 增加队列数 |
| 软中断 | `/proc/net/softnet_stat` 第 2 列（dropped）、第 3 列（squeezed） | 增大 `netdev_budget`、`netdev_max_backlog`；开启 RSS/RPS 把负载分到多个 CPU |
| 防火墙 / conntrack | `conntrack -S` 的 drop、`nf_conntrack: table full` 日志 | 增大 `nf_conntrack_max`，或对大流量服务不做连接跟踪 |
| UDP 接收缓冲区 | `nstat` 里 `UdpRcvbufErrors` | 应用里 `SO_RCVBUF`，同时调大 `net.core.rmem_max` 上限 |
| TCP 监听队列 | `TcpExtListenOverflows`、`TcpExtListenDrops` | 调大 `listen()` 的 backlog 和 `net.core.somaxconn`；应用及时 accept |
| TCP 缓冲区 | `ss -tmi` 看 rcv\_space、wscale、cwnd | `net.ipv4.tcp_rmem` / `tcp_wmem` 的上限要 ≥ BDP（第 34 讲） |
| 发送队列 | `tc -s qdisc` 的 dropped / overlimits | 选择合适的 qdisc；限速要设在真正的瓶颈处 |

- **缓冲区不是越大越好**：缓冲区吸收的是**突发**。如果应用长期处理不过来，缓冲区再大也只是晚一点满，而且满之前每个包都要排很久队，延迟暴涨（这就是「缓冲区膨胀 bufferbloat」）。根本办法是让消费者变快：多线程、多进程加 `SO_REUSEPORT` 分摊、批量收包（`recvmmsg`）
- **卸载（offload）**：TSO、GSO、GRO、校验和卸载把重复劳动交给网卡或批量处理，能把 CPU 开销降一个量级。代价是抓包时看到的「包」比 MTU 大得多，排障时不要被吓到
- **中断合并**：网卡攒几个包或等几微秒再发一次中断，吞吐高了，单包延迟也高了一点。低延迟交易系统会关掉它，甚至用忙轮询（busy polling）
- **绕过内核**：DPDK 让用户态程序直接轮询网卡，完全不经过内核协议栈；AF\_XDP 是内核提供的「快速通道」，把包在最早的位置交给用户态（第 46 讲）；RDMA 则让网卡直接读写远端内存（第 9 讲）。它们都在用「放弃通用性」换「省掉内核这一大段路」

### 动手实践

**第一步：计数器快照工具**。排查主机丢包，最有效的办法是「出问题前后各拍一张快照，看哪些计数器在涨」。存为 `netcounters.py`：

```python
# 内核网络计数器「前后对比」：把 /proc 里散落的几百个计数器拍两次快照，只打印变化了的那些
# 用法：python3 netcounters.py <秒数>        或在别的程序里 import 后用 snapshot() / diff()
import sys, time

def snapshot():
    snap = {}
    for path in ("/proc/net/snmp", "/proc/net/netstat"):          # 协议层：IP/TCP/UDP 的各种计数
        lines = open(path).read().split("\n")
        for head, vals in zip(lines[0::2], lines[1::2]):
            if head:
                proto, names = head.split(":")[0], head.split()[1:]
                for n, v in zip(names, vals.split()[1:]):
                    snap[f"{proto}.{n}"] = int(v)
    for line in open("/proc/net/dev").readlines()[2:]:            # 网卡层：每块网卡收发、错误、丢弃
        name, rest = line.split(":"); v = rest.split()
        for i, n in ((0, "rx_bytes"), (1, "rx_packets"), (3, "rx_drop"), (8, "tx_bytes"), (11, "tx_drop")):
            snap[f"dev.{name.strip()}.{n}"] = int(v[i])
    for cpu, line in enumerate(open("/proc/net/softnet_stat")):  # 软中断层：每个 CPU 处理了多少包、因队列满丢了多少
        v = [int(x, 16) for x in line.split()]
        snap[f"softnet.cpu{cpu}.processed"], snap[f"softnet.cpu{cpu}.dropped"], snap[f"softnet.cpu{cpu}.squeezed"] = v[0], v[1], v[2]
    return snap

def diff(a, b, keys=None):
    return {k: b[k] - a[k] for k in b if k in a and b[k] != a[k] and (not keys or any(s in k for s in keys))}

if __name__ == "__main__":
    a = snapshot(); time.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 5); b = snapshot()
    for k, v in sorted(diff(a, b).items()):
        print(f"{k:45} +{v}")
```

运行 `python3 netcounters.py 5`，在这 5 秒里打开几个网页、`curl` 一个不存在的端口、往一个没人监听的 UDP 端口发几个包，然后对照输出：哪些是握手、哪些是 RST（`Tcp.OutRsts`）、哪些是「端口不可达」（`Icmp.OutDestUnreachs`）。我在本机用 1 次失败的 TCP 连接加 100 个 UDP 包验证过，看到的正是 `Tcp.AttemptFails +1`、`Tcp.OutRsts +1`、`Icmp.OutDestUnreachs +100`。很多发行版自带的 `nstat` 命令做的是同一件事。

**第二步：制造一次接收缓冲区溢出**。存为 `udp_overflow.py`（和 `netcounters.py` 放在同一个目录）：

```python
# UDP 接收缓冲区溢出：接收方处理得慢，发送方「突发」或「持续」地发，看缓冲区大小对丢包的影响
# 用法：python3 udp_overflow.py            （两种发送模式 × 3 种接收缓冲区大小）
import socket, threading, time
from netcounters import snapshot, diff

N, SIZE = 20000, 1000

def run(rcvbuf, burst):
    r = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    r.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, rcvbuf)      # 内核会翻倍（含管理开销），但不超过 rmem_max 的 2 倍
    r.bind(("127.0.0.1", 0)); r.settimeout(0.5); port = r.getsockname()[1]
    got = 0
    def receiver():
        nonlocal got
        try:
            while True:
                r.recv(2048); got += 1
                if got % 50 == 0: time.sleep(0.001)                 # 模拟应用处理慢：每 50 个包歇 1 ms
        except socket.timeout:
            pass
    th = threading.Thread(target=receiver); th.start()
    before = snapshot()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for i in range(N):
        s.sendto(b"x" * SIZE, ("127.0.0.1", port))
        if burst and i % 2000 == 1999:
            time.sleep(0.3)                                         # 突发模式：每 2000 个包停 0.3 秒，给接收方喘息
    th.join(); after = snapshot()
    d = diff(before, after, ["Udp.RcvbufErrors", "Udp.InDatagrams", "Udp.InErrors"])
    real = r.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)
    print(f"请求 {rcvbuf // 1024:>5} KB（内核实给 {real // 1024:>5} KB）：发 {N}，应用收到 {got:>5}，"
          f"丢 {N - got:>5}；内核计数 RcvbufErrors +{d.get('Udp.RcvbufErrors', 0)}")

for burst in (True, False):
    print("\n== 突发流量（每 2000 包停 0.3 秒）==" if burst else "\n== 持续超载（一口气发完）==")
    for kb in (64, 1024, 8192):
        run(kb * 1024, burst)
print("\n内核允许的上限 net.core.rmem_max =", open("/proc/sys/net/core/rmem_max").read().strip(), "字节")
```

我在本机实测的输出：

```text
== 突发流量（每 2000 包停 0.3 秒）==
请求    64 KB（内核实给   128 KB）：发 20000，应用收到  2300，丢 17700；内核计数 RcvbufErrors +17700
请求  1024 KB（内核实给  2048 KB）：发 20000，应用收到  9570，丢 10430；内核计数 RcvbufErrors +10430
请求  8192 KB（内核实给  8192 KB）：发 20000，应用收到 20000，丢     0；内核计数 RcvbufErrors +0

== 持续超载（一口气发完）==
请求    64 KB（内核实给   128 KB）：发 20000，应用收到  1346，丢 18654；内核计数 RcvbufErrors +18654
请求  1024 KB（内核实给  2048 KB）：发 20000，应用收到  2786，丢 17214；内核计数 RcvbufErrors +17214
请求  8192 KB（内核实给  8192 KB）：发 20000，应用收到  4963，丢 15037；内核计数 RcvbufErrors +15037

内核允许的上限 net.core.rmem_max = 4194304 字节
```

三个要点：

- **丢包数和内核计数器完全对得上**：这些包已经到了本机，是内核在 socket 缓冲区门口扔掉的，交换机和链路上查不到任何问题
- **突发流量**：缓冲区从 128 KB 加到 8 MB，丢包从 89% 降到 0——缓冲区足够装下一整次突发，接收方在停顿期间慢慢消化
- **持续超载**：缓冲区再大，丢包率也只从 93% 降到 75%。应用处理不过来，就只能让应用变快

还有一个细节：请求 8192 KB 实际只给了 8192 KB 而不是两倍，因为被 `net.core.rmem_max`（4 MB）的两倍封顶了。很多人在程序里设了大缓冲区却没效果，就是忘了调这个系统上限。

**第三步：在实验底座上测吞吐并观察卸载**（需要 Docker，未在本机实测）

```bash
docker exec -d vps iperf3 -s
docker exec pc-a iperf3 -c 203.0.113.100 -t 5              # 单流吞吐
docker exec pc-a iperf3 -c 203.0.113.100 -t 5 -P 4         # 4 条并行流
docker exec pc-a iperf3 -c 203.0.113.100 -t 5 -u -b 2G     # UDP 超速发送，看对端报告的丢包率
docker exec vps sh -c 'cat /proc/net/snmp | grep Udp:'      # 对端 RcvbufErrors 是否在涨

docker exec pc-a apk add --no-cache ethtool >/dev/null
docker exec pc-a ethtool -k eth0 | grep -E "segmentation|generic-receive"   # 看哪些卸载开着
docker exec pc-a ss -tmi dst 203.0.113.100                 # 传输进行时：看 cwnd、rtt、发送缓冲区占用
```

容器里用的是虚拟网卡（veth），环形缓冲区和硬件队列那几项看不到；在一台有物理网卡的 Linux 服务器上，可以再试 `ethtool -S`、`ethtool -g`、`ethtool -l` 和 `cat /proc/interrupts | grep eth`，看看网卡有几个队列、中断分在哪些 CPU 上。

**完成标准**

- [ ] 能不看笔记画出接收路径的 7 个环节，并说出每一环丢包时看哪个计数器
- [ ] `udp_overflow.py` 复现了「突发靠缓冲区、超载靠提速」的结论
- [ ] 用 `netcounters.py` 解释了自己电脑上一段真实操作引起的计数器变化

### 自测题

1. 一个 UDP 日志收集服务在流量高峰丢日志，交换机和网卡都没有丢包计数。你会先看哪个计数器？有哪几种解决办法？
2. 为什么 `/proc/net/softnet_stat` 里所有包都集中在 cpu0 是个危险信号？
3. 把 TCP 接收缓冲区上限调到 1 GB，会有什么副作用？

**参考答案**

1. 先看 `Udp RcvbufErrors`。若在涨，说明应用来不及读：调大 `SO_RCVBUF` 和 `rmem_max` 吸收高峰；用多个进程加 `SO_REUSEPORT` 并行接收；用 `recvmmsg` 批量收；或把处理逻辑移出接收线程。
2. 说明网卡只有一个队列或 RSS/RPS 没开，所有收包软中断都压在一个 CPU 上，这个 CPU 一满就开始丢（dropped / squeezed 会涨），而其他 CPU 闲着。
3. 每条连接最多能吃掉 1 GB 内存，连接一多就内存紧张；接收方缓冲得越多，发送方越能把数据堆在路上，排队延迟也可能上升。上限只需略大于实际最大 BDP 即可。

---

[← 第 44 讲](lecture-44.md) · [第九部分：安全攻防、内核与可编程网络](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l45/) · [第 46 讲 →](lecture-46.md)
