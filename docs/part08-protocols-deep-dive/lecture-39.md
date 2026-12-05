# 第 39 讲：时间同步 NTP 与 PTP

**实践目标：写一对 NTP 服务器和客户端，让服务器故意「快 2.5 秒」，看客户端怎么只靠 4 个时间戳就同时算出网络延迟和钟差；再查看自己电脑的时间同步状态。**

**核心问题：消息在网上走需要时间，那「服务器告诉我现在几点」这句话到我这儿时已经过时了，该怎么补偿？**

### 使用场景

- **TLS 证书校验**：电脑时间错了，证书会被判为「还没生效」或「已过期」，所有 HTTPS 都打不开（第 35 讲）
- **日志与排障**：多台机器的日志要按时间对齐才能还原故障经过，钟差几秒就会把顺序搞反
- **分布式系统**：数据库事务排序、令牌过期、缓存失效都依赖时间
- **金融交易、电信基站、工业控制**：需要微秒甚至纳秒级的同步，这是 PTP 的主场
- **AI 集群**：分析跨机通信瓶颈时，各节点的性能追踪要按时间拼在一起，钟不准就看不出谁在等谁

### 交互流程

NTP 的一次查询只有一问一答，但记下了 4 个时间戳：

1. **T1**：客户端发出请求的时刻（按客户端的钟），写在请求里
2. **T2**：服务器收到请求的时刻（按服务器的钟）
3. **T3**：服务器发出回复的时刻（按服务器的钟），回复里带上原样的 T1 以及 T2、T3
4. **T4**：客户端收到回复的时刻（按客户端的钟）

然后两个公式：

- **往返网络延迟** = (T4 − T1) − (T3 − T2)，即「客户端等了多久」减去「服务器处理用了多久」。这里两个差值各自在同一只钟上算，所以和钟差无关
- **钟差** = \[(T2 − T1) + (T3 − T4)\] / 2。它的前提是**去程和回程一样长**。如果去程 10 ms、回程 30 ms，算出的钟差就会偏 10 ms——这是 NTP 精度的根本上限

拿到钟差后，客户端一般不会把时钟「跳」过去（时间倒退会让很多程序出错），而是让时钟稍微走快或走慢一点，慢慢「追」上去；只有差得太多（比如开机时）才直接跳。

### 关键机制

- **层级（stratum）**：原子钟、GPS 是第 0 层；直接接在它们上的服务器是第 1 层；向第 1 层同步的是第 2 层，以此类推。层级越小离源头越近，但不一定对你更准——网络路径的不对称往往影响更大
- **多服务器投票**：客户端同时问多台服务器，淘汰那些和大多数对不上的（可能是坏的或被篡改的）。`pool.ntp.org` 就是全球志愿者服务器的集合
- **安全**：普通 NTP 没有认证，可以被伪造；NTS（Network Time Security）用 TLS 先交换密钥，然后给每个 NTP 报文加上认证。另外开放的 NTP 服务器曾被大量用于「放大攻击」（小请求换大回复，伪造源地址去打受害者）
- **NTP 和 PTP 的区别**：

|  | NTP | PTP（IEEE 1588） |
| --- | --- | --- |
| 典型精度 | 公网几毫秒，局域网亚毫秒 | 微秒到纳秒 |
| 时间戳在哪打 | 操作系统软件里（受调度和协议栈延迟影响） | 网卡硬件里，包离开网线的那一刻 |
| 交换机参与吗 | 不参与 | 支持 PTP 的交换机会把包在自己里面停留的时间写进包里（透明时钟），消除排队延迟 |
| 交互 | 客户端主动问 | 主时钟定期发 Sync / Follow\_Up，从时钟发 Delay\_Req，主时钟回 Delay\_Resp，同样凑出 4 个时间戳 |
| 用在哪 | 几乎所有电脑和服务器 | 金融、电信、工业、广播、部分数据中心 |

注意 PTP 的数学和 NTP 是同一套：都是 4 个时间戳、都假设路径对称。它的精度提升来自「时间戳打得更准」和「消除中间排队」，不是换了公式。

### 动手实践

**第一步：看自己电脑的同步状态**

```bash
timedatectl                       # Linux：看 “System clock synchronized: yes”
chronyc tracking                  # 如果用的是 chrony：看当前层级、钟差、频率偏差
chronyc sources -v                # 看同时在问哪些服务器，各自的延迟和偏差
sntp pool.ntp.org                 # macOS：直接算一次钟差
```

**第二步：写一个「钟不准」的 NTP 服务器**。存为 `sntp_server.py`：

```python
# 极简 NTP 服务器：故意让自己的钟比真实时间快 OFFSET 秒，方便看客户端能否算出差值
# 用法：python3 sntp_server.py [钟差秒数]   （监听 UDP 1123，避免占用系统的 123 端口）
import socket, struct, sys, time

OFFSET = float(sys.argv[1]) if len(sys.argv) > 1 else 2.5
NTP_EPOCH = 2208988800                       # NTP 从 1900 年开始计时，Unix 从 1970 年

def ntp_ts(t):                               # 转成 NTP 的 64 位时间戳：32 位秒 + 32 位秒的小数
    t += NTP_EPOCH
    return struct.pack("!II", int(t), int((t % 1) * 2**32))

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(("0.0.0.0", 1123))
print(f"NTP 服务器监听 UDP 1123，钟比真实时间快 {OFFSET} 秒")
while True:
    data, addr = s.recvfrom(48)
    t2 = time.time() + OFFSET                # T2：服务器收到请求的时刻（按服务器的钟）
    time.sleep(0.005)                        # 模拟服务器处理耗时
    t3 = time.time() + OFFSET                # T3：服务器发出回复的时刻
    reply = bytes([0x24, 1, 0, 0]) + b"\0" * 20 + data[40:48] + ntp_ts(t2) + ntp_ts(t3)
    s.sendto(reply, addr)                    # 把客户端发来的 T1 原样带回，再附上 T2、T3
```

**第三步：写客户端**。存为 `sntp_client.py`：

```python
# 极简 NTP 客户端：用 4 个时间戳同时算出「网络往返延迟」和「本机钟与服务器钟的差值」
# 用法：python3 sntp_client.py [服务器] [端口]   （公网可试 pool.ntp.org 123）
import socket, struct, sys, time

server = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 1123
NTP_EPOCH = 2208988800

def ntp_ts(t):
    t += NTP_EPOCH
    return struct.pack("!II", int(t), int((t % 1) * 2**32))

def from_ntp(b):
    sec, frac = struct.unpack("!II", b)
    return sec - NTP_EPOCH + frac / 2**32

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(3)
t1 = time.time()                                        # T1：客户端发出请求
s.sendto(bytes([0x23]) + b"\0" * 39 + ntp_ts(t1), (server, port))   # 0x23：版本 4，客户端模式
data, _ = s.recvfrom(48)
t4 = time.time()                                        # T4：客户端收到回复
t2, t3 = from_ntp(data[32:40]), from_ntp(data[40:48])

delay = (t4 - t1) - (t3 - t2)                           # 往返网络延迟 = 总耗时 - 服务器处理耗时
offset = ((t2 - t1) + (t3 - t4)) / 2                    # 钟差：假设去程和回程一样长
print(f"往返网络延迟：{delay * 1000:.2f} ms")
print(f"服务器的钟比本机{'快' if offset > 0 else '慢'} {abs(offset):.4f} 秒")
```

```bash
python3 sntp_server.py 2.5 &
python3 sntp_client.py            # 我实测：往返网络延迟 0.42 ms，服务器的钟比本机快 2.5000 秒
python3 sntp_client.py pool.ntp.org 123   # 问真实的公网服务器：看你电脑的钟差和延迟
```

注意服务器里那句 `time.sleep(0.005)`：客户端总共等了 5 ms 多，但算出的网络延迟只有零点几毫秒——因为 T3 − T2 已经把服务器处理时间扣掉了。

**第四步：制造不对称**。用第五部分的实验底座（lab-up.sh），服务器跑在 vps（203.0.113.100），客户端跑在 pc-a，只在 gw-a 的公网口 eth0 这**一个方向**上加 20 ms 延迟（`docker exec gw-a tc qdisc add dev eth0 root netem delay 20ms`）。服务器不加钟差（参数 0），看客户端是不是「凭空」算出了约 10 ms 的钟差。（这一步用 Docker 拓扑，我未在本机实测。）

**完成标准**

- [ ] 本地实验算出了接近 2.5 秒的钟差和亚毫秒级延迟
- [ ] 用 pool.ntp.org 测出了自己电脑的真实钟差
- [ ] 在不对称延迟实验里看到了大约一半不对称量的误差，并能解释为什么

### 自测题

1. 为什么网络延迟的公式不受钟差影响，而钟差的公式受路径不对称影响？
2. 一台服务器重启后时间慢了 3 年，会先出现什么网络症状？
3. PTP 为什么要在网卡硬件里打时间戳？

**参考答案**

1. 延迟公式里的 T4−T1 和 T3−T2 各自在同一只钟上相减，钟差被抵消；钟差公式把两只钟的读数相减，必须假设去回各占一半延迟，不对称时一半的差异就变成误差。
2. HTTPS 大面积失败：证书在它看来「还没生效」。之后还会有令牌校验失败、日志时间错乱等。
3. 软件打时间戳时，包在操作系统和协议栈里等待的时间是不确定的（几微秒到几毫秒），这部分抖动直接变成误差；硬件在包离开或到达网线的那一刻打戳，把这部分去掉了。

---

[← 第 38 讲](lecture-38.md) · [第八部分：协议原理深入](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l39/) · [第 40 讲 →](lecture-40.md)
