# 第 36 讲：QUIC 与 HTTP/3

**实践目标：用模拟器量化 TCP 队头阻塞到底有多严重；在真实网站上找到「这个网站支持 HTTP/3」的两种证据，并用浏览器和 Wireshark 看到一次真实的 QUIC 连接。**

**核心问题：TCP 已经用了四十多年，为什么要在 UDP 上重新造一个传输层？** 因为 TCP 的几个根本问题在内核和中间设备里「改不动」，而 UDP 几乎哪里都能通过，把新协议放在它上面、实现在应用里，就能快速部署和迭代。

### 使用场景

HTTP/3 网站和 API（大型网站、CDN 已广泛支持），移动端 App（网络切换频繁），以及一批建在 QUIC 上的新协议：WebTransport（浏览器里的低延迟双向传输）、MASQUE（在 HTTP/3 里做代理和隧道）、DNS over QUIC、第 33 讲提到的 Media over QUIC。QUIC 的标准是 RFC 9000，HTTP/3 是 RFC 9114。

### TCP + TLS 的四个痛点，QUIC 怎么解决

| 痛点 | TCP + TLS 的情况 | QUIC 的做法 |
| --- | --- | --- |
| 建连慢 | TCP 握手 1 个往返 + TLS 1.3 握手 1 个往返 | 传输和加密握手合并，新连接 1 个往返，恢复连接可 0 个往返 |
| 队头阻塞 | HTTP/2 把多个请求放在一条 TCP 里，丢一个包所有请求都等 | 每个流独立保证顺序，丢包只影响它所在的流 |
| 换网就断 | 连接由「四元组」标识，手机从 Wi-Fi 切到 5G，IP 变了，连接就断 | 连接由连接 ID 标识，IP 变了可以继续（连接迁移） |
| 难以演进 | 实现在内核里，头部明文，中间设备会读甚至改它 | 实现在应用里，几乎所有头部字段都加密，中间设备无从干预 |

| 协议组合 | 建连 | 加密握手 | 请求与第一个字节 | 合计往返数 |
| --- | --- | --- | --- | --- |
| TCP + TLS 1.2 + HTTP | 1 | 2 | 1 | 4 |
| TCP + TLS 1.3 + HTTP | 1 | 1 | 1 | 3 |
| QUIC（HTTP/3），新连接 | 1（传输与加密合并） | — | 1 | 2 |
| QUIC 0-RTT，恢复连接 | 0 | — | 1 | 1 |

跨大洲 RTT 常在 150 ms 左右，从 TLS 1.2 换到 QUIC，光建连就能少等几百毫秒。

### 交互流程：一次 QUIC 新连接

1. **客户端 Initial 包**：里面放着 TLS 1.3 的 ClientHello（含密钥交换公钥和 ALPN=h3），以及客户端选的连接 ID。为防被用来放大攻击，这个包要填充到至少 1200 字节
2. **服务器回 Initial + Handshake 包**：ServerHello，以及加密的证书、签名和 Finished——也就是第 35 讲的第 2–3 步，只是装在 QUIC 里
3. **客户端发 Handshake Finished，同一时间就发出第一个 HTTP/3 请求**：此时只用了 1 个往返
4. **之后**：每个请求占一个双向流；包号只增不减（重传的内容用新包号发，不会分不清哪个是重传）；确认采用「收到了哪些区间」的形式

**浏览器怎么知道该用 HTTP/3**：第一次通常先走 TCP，服务器在响应头里用 `Alt-Svc: h3=":443"` 告诉它「我也支持 HTTP/3」，下次就试 QUIC；或者在 DNS 里查到 HTTPS 类型记录（含 alpn=h3），第一次就用。如果网络屏蔽了 UDP，浏览器会自动退回 TCP。

### 关键机制

- **两级流量控制**：每个流有自己的窗口，整条连接也有一个总窗口
- **拥塞控制可插拔**：和 TCP 一样用 CUBIC 或 BBR 等，但实现在用户态，更新不用升级操作系统
- **QPACK**：HTTP/3 的头部压缩。HTTP/2 的 HPACK 依赖严格有序，在多流乱序的 QUIC 上会重新引入队头阻塞，所以重新设计了
- **代价**：用户态处理 UDP 的 CPU 开销通常高于内核 TCP；企业防火墙看不到内容，很多公司干脆屏蔽 UDP 443

### 动手实践

**第一步：量化队头阻塞**。存为 `hol.py`：

```python
# 队头阻塞模拟：一条连接上同时传 4 个文件（流），对比 TCP（HTTP/2）与 QUIC（HTTP/3）
# TCP 只保证「整条连接」按顺序交付：丢一个包，后面所有流的包都得等它重传到了才能交给应用
# QUIC 按「流」分别保证顺序：丢一个包，只有它所在的那个流需要等
import random

STREAMS, PER_STREAM = 4, 200          # 4 个流，每个 200 个包，轮流交错发送
TX, OWD, RTT = 0.1, 20.0, 40.0        # 每 0.1 ms 发一个包，单程 20 ms，重传要多等约 1 个 RTT

def run(loss, seed=1):
    random.seed(seed)
    pkts = []                                       # (流号, 到达时间)
    for i in range(STREAMS * PER_STREAM):
        arrive = i * TX + OWD + (RTT if random.random() < loss else 0)
        pkts.append((i % STREAMS, arrive))
    tcp_wait = quic_wait = 0.0
    tcp_ready = 0.0
    quic_ready = [0.0] * STREAMS
    for stream, arrive in pkts:                     # 按发送顺序，算每个包「能交给应用」的时刻
        tcp_ready = max(tcp_ready, arrive)          # TCP：要等前面所有包都到
        quic_ready[stream] = max(quic_ready[stream], arrive)   # QUIC：只等本流前面的包
        tcp_wait += tcp_ready - arrive
        quic_wait += quic_ready[stream] - arrive
    n = len(pkts)
    return tcp_wait / n, quic_wait / n

print(f"{'丢包率':>6} {'TCP 平均额外等待':>14} {'QUIC 平均额外等待':>15}")
for loss in (0.0, 0.001, 0.01, 0.03):
    t, q = run(loss)
    print(f"{loss:>6.1%} {t:>12.2f} ms {q:>13.2f} ms")
```

我跑出的结果（每个包因为「前面有包没到」而多等的平均时间）：丢包 0.1% 时 TCP 9.31 ms、QUIC 2.31 ms；1% 时 TCP 30.42 ms、QUIC 13.67 ms；3% 时 TCP 35.74 ms、QUIC 27.21 ms。丢包很多时两者会接近，因为每个流自己也在不断丢包。

**第二步：找到网站支持 HTTP/3 的证据**。在你自己的电脑上：

```bash
curl -sI https://www.cloudflare.com | grep -i alt-svc     # 响应头里的 h3 声明
dig +short www.cloudflare.com HTTPS                       # DNS 里的 HTTPS 记录（含 alpn）
curl -V | grep -i http3 && curl -sI --http3 https://www.cloudflare.com | head -1   # 如果你的 curl 支持 HTTP/3
```

**第三步：在浏览器里看**。打开一个大型网站，按 F12 打开开发者工具 → Network（网络），在列标题上右键勾选 Protocol（协议），刷新页面，看哪些请求是 h3、哪些是 h2。

**第四步：用 Wireshark 看 QUIC**。先设置环境变量让浏览器输出 TLS 密钥，再从这个终端启动浏览器（以 macOS + Chrome 为例）：

```bash
export SSLKEYLOGFILE=$HOME/tls-keys.log
open -na "Google Chrome" --args --user-data-dir=/tmp/chrome-lab
```

Wireshark 里抓包并用过滤条件 `quic`，再在设置 → Protocols → TLS 里把 (Pre)-Master-Secret log filename 指向 `tls-keys.log`，就能看到解密后的 QUIC 帧和 HTTP/3 请求。做完删掉 tls-keys.log，里面是你这段时间所有 HTTPS 通信的密钥。

**完成标准**

- [ ] 跑通 hol.py，并把 STREAMS 改成 1 和 16，说明流越多 QUIC 的优势为什么越大
- [ ] 找到至少两个支持 HTTP/3 的网站的 Alt-Svc 或 HTTPS 记录
- [ ] 在 Wireshark 里找到 Initial、Handshake 和 1-RTT 三种包，对应到交互流程的第 1–3 步

### 自测题

1. QUIC 为什么选择建在 UDP 上，而不是定义一个和 TCP、UDP 平级的新协议？
2. 手机从 Wi-Fi 切到 5G 时，QUIC 连接为什么能不断？第 22 讲的四层负载均衡器要做什么配合？
3. 公司防火墙为什么常屏蔽 UDP 443？这会让网站打不开吗？

**参考答案**

1. 互联网上大量 NAT 和防火墙只认识 TCP 和 UDP，新协议号几乎无法通过；UDP 几乎不加任何功能，正好用来「搭载」。
2. 连接由连接 ID 标识而不是 IP 和端口，服务器收到新地址来的同一连接 ID 会验证后继续；负载均衡器要按连接 ID（而不是五元组）把包送到同一台后端。
3. 为了能检查和管控流量（QUIC 的内容和大部分头部都加密）。网站不会打不开，浏览器会自动退回 TCP 上的 HTTP/2。

---

[← 第 35 讲](lecture-35.md) · [第八部分：协议原理深入](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l36/) · [第 37 讲 →](lecture-37.md)
