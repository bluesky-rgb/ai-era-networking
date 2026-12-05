# 第 42 讲：邮件（SMTP / IMAP）与网络电话（SIP）

**实践目标：一行一行手动完成一次 SMTP 发信对话；用 dig 查出一个域名的 MX、SPF、DMARC 记录；再在本机模拟一通完整的 SIP 电话，看清「信令」和「语音」是怎么分开走的。**

**核心问题：这两个协议都比互联网网页还老，却今天仍在全球运转。它们各自是怎么把「找到对方」和「送达内容」拆开的？邮件又是怎么在一个没有身份验证的协议上后来补上防伪造的？**

### 使用场景

- **业务发信**：注册验证码、告警通知、账单。最常见的问题是「发出去了但进了垃圾箱」，几乎都和 SPF / DKIM / DMARC 有关
- **自建邮件或接入企业邮箱**：配置 MX 记录、各种验证记录
- **客户端收信**：手机、电脑上的邮件客户端用 IMAP 从服务器同步邮件
- **企业电话、呼叫中心、运营商 VoLTE**：都用 SIP 建立通话；AI 语音客服接入电话网，底下通常也是 SIP + RTP

### 交互流程

**一封邮件的旅程**（alice@a.com 写信给 bob@b.com）：

1. alice 的客户端登录 a.com 的发信服务器（587 端口，先 STARTTLS 再认证），把信交给它
2. a.com 的服务器查 **b.com 的 MX 记录**，得知应该送到 mx.b.com
3. 它连上 mx.b.com 的 **25 端口**，用 SMTP 对话把信送过去（服务器之间不登录，这正是伪造邮件的根源）
4. mx.b.com 做各种检查（下面的 SPF / DKIM / DMARC、反垃圾评分），存进 bob 的邮箱
5. bob 的客户端用 **IMAP**（993 端口，TLS）同步邮件：邮件留在服务器上，已读、文件夹等状态在多个设备间同步。老的 POP3 则是把邮件下载到本地

SMTP 对话本身是纯文本、一问一答：`EHLO` → `MAIL FROM`（信封上的发件人）→ `RCPT TO`（信封上的收件人）→ `DATA`（信纸内容，含信纸上的 From/To/Subject）→ 单独一行 `.` 结束 → `QUIT`。服务器每步回一个三位数的码：2 开头成功，3 开头「继续说」，4 开头「暂时失败，稍后重试」，5 开头「永久失败」。

注意**信封和信纸是两回事**：投递只看信封（MAIL FROM / RCPT TO），而你在客户端看到的发件人是信纸里的 From。两者可以完全不同——群发、密送和伪造都利用了这一点。

**一通 SIP 电话**（alice 打给 bob）：

1. **INVITE**：alice 发起呼叫，消息体里的 **SDP** 说明「我在哪个 IP 和端口收语音、支持哪些编码」
2. **100 Trying** / **180 Ringing**：收到了、对方在响铃
3. **200 OK**：bob 接听，带上自己的 SDP（自己的语音端口、选中的编码）
4. **ACK**：alice 确认。INVITE / 200 / ACK 就是 SIP 的「三次握手」
5. 双方按 SDP 里的地址互发 **RTP** 语音包（第 33 讲），完全不经过 SIP 服务器
6. **BYE** / **200 OK**：挂断

真实网络里，中间还有 **Registrar**（手机开机时登记「我现在在这个 IP」）和 **Proxy**（按登记信息把 INVITE 转给 bob）。这就是「找到对方」和「送达内容」的分离：信令走服务器、语音尽量点对点。

### 关键机制

**邮件防伪造的三件套（都放在 DNS 的 TXT 记录里，第 38 讲）**

| 机制 | 回答什么问题 | 怎么做 |
| --- | --- | --- |
| SPF | 这台发信服务器有没有资格代表这个域发信？ | 域名公布允许发信的 IP 列表；收信方拿连接来源 IP 和信封发件域对照 |
| DKIM | 信的内容有没有被改过？是不是这个域签发的？ | 发信服务器用私钥给部分头部和正文签名，公钥放在 `选择器._domainkey.域名` |
| DMARC | 上面两个验证失败了怎么办？通过的域和信纸上的 From 一致吗？ | 域名在 `_dmarc.域名` 声明策略（放行 / 进垃圾箱 / 拒收）和报告地址 |

DMARC 最关键的是「对齐」：SPF 验的是信封上的域，DKIM 验的是签名的域，但用户看到的是信纸上的 From。DMARC 要求至少有一个通过的验证，其域名和 From 一致，这才堵住了「信封合法、信纸冒充」的漏洞。

- **发信 IP 的信誉**：云服务器默认常封 25 端口，即使不封，新 IP 或家庭宽带 IP 发信也很容易被拒。还要配好反向解析（PTR）。所以业务发信大多交给专业的发信服务
- **传输加密**：服务器之间用 STARTTLS（先明文对话，再升级成 TLS）。它的弱点是中间人可以删掉「我支持 STARTTLS」这一行，让双方退回明文；MTA-STS 和 DANE 就是为了强制使用 TLS
- **SIP 过 NAT 很痛苦**：SDP 里写的是自己的内网 IP，对方按这个地址发语音当然发不到。解决办法与第 16 讲和 WebRTC 完全相同：STUN 查自己的公网地址、ICE 试探可通路径、TURN 中继；运营商则在边界放置 SBC（会话边界控制器）改写地址
- **SIP 和 WebRTC 的关系**：WebRTC 沿用了 SDP 和 RTP，但没有规定信令（各家自己用 WebSocket 传），并强制加密（SRTP）。所以浏览器打电话到普通电话网，只需要一个网关做信令和加密的转换
- **安全**：公网上暴露的 SIP 服务器会被大量扫描和盗打（用你的线路打国际长途），必须开认证、限制来源、用 TLS（5061）和 SRTP

### 动手实践

**第一步：查一个真实域名的邮件相关记录**

```bash
dig gmail.com MX +short                      # 信该送到哪几台服务器，数字越小越优先
dig gmail.com TXT +short | grep spf          # SPF
dig _dmarc.gmail.com TXT +short              # DMARC 策略：看 p= 后面是 none、quarantine 还是 reject
```

再打开你邮箱里任意一封信，选择「显示原始邮件」，找到 `Received:`（从下往上是它经过的每一台服务器）、`DKIM-Signature:` 和 `Authentication-Results:`（spf=pass、dkim=pass、dmarc=pass）。

**第二步：手动走一遍 SMTP 对话**。先起一个测试用的邮件服务器 Mailpit（它收下所有信但不往外发，有网页可看）：

```bash
docker run -d --name mailpit -p 1025:1025 -p 8025:8025 axllent/mailpit
```

存为 `smtp_send.py`：

```python
# 手动走一遍 SMTP 对话：每发一条命令，就打印服务器的回应码，看清邮件是怎么「一问一答」送出去的
# 用法：python3 smtp_send.py <SMTP 服务器> <端口>   （实验里用 mailpit：端口 1025，不需要认证）
import socket, sys

host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 1025
s = socket.create_connection((host, port))
f = s.makefile("rb")

def reply():
    while True:                                   # 多行回应以「码-」开头，最后一行是「码 空格」
        line = f.readline().decode().rstrip()
        print("  服务器：", line)
        if line[3:4] != "-":
            return int(line[:3])

def send(cmd):
    print("客户端：", cmd if len(cmd) < 60 else cmd[:60] + "…")
    s.sendall((cmd + "\r\n").encode())
    return reply()

reply()                                           # 220：服务器先打招呼
send("EHLO lab-client")                           # 250：报上自己的名字，服务器列出支持的扩展
send("MAIL FROM:<alice@lab.test>")                # 250：信封上的发件人
send("RCPT TO:<bob@lab.test>")                    # 250：信封上的收件人（可以有多个）
send("DATA")                                      # 354：开始发信件正文
send("From: alice@lab.test\r\nTo: bob@lab.test\r\nSubject: hello from raw SMTP\r\n\r\n"
     "This mail was sent line by line.\r\n.")     # 单独一行「.」表示正文结束；250：已接收
send("QUIT")                                      # 221：再见
```

运行 `python3 smtp_send.py 127.0.0.1 1025`，应依次看到 220、250、250、250、354、250、221，然后在浏览器打开 `http://127.0.0.1:8025` 看到这封信。我用一个模拟的 SMTP 服务器验证过这个脚本的对话顺序和回应码解析，Mailpit 那一步需要 Docker，未在本机实测。

**练习**：把信封的 `MAIL FROM` 改成 `ceo@lab.test`、信纸的 `From:` 改成 `boss@bank.example`，再发一封。在 Mailpit 里看到的发件人是哪个？这就是为什么需要 DMARC 对齐。

**第三步：在本机模拟一通 SIP 电话**。存为 `sip_call.py`：

```python
# 用两个 UDP 套接字在本机模拟一通 SIP 电话：主叫 alice 呼叫被叫 bob
# 信令走 SIP（文本，和 HTTP 很像），通话内容走另外协商出来的 RTP 端口
# 用法：python3 sip_call.py
import socket, struct, threading, time

ALICE, BOB = ("127.0.0.1", 5060), ("127.0.0.1", 5062)
CALL_ID = "a84b4c76e66710@lab.test"

def sdp(rtp_port):          # SDP：告诉对方「我在哪个 IP 和端口收语音、用什么编码」
    return (f"v=0\r\no=- 1 1 IN IP4 127.0.0.1\r\ns=call\r\nc=IN IP4 127.0.0.1\r\nt=0 0\r\n"
            f"m=audio {rtp_port} RTP/AVP 0\r\na=rtpmap:0 PCMU/8000\r\n")

def msg(first_line, cseq, body=""):
    return (f"{first_line}\r\nVia: SIP/2.0/UDP 127.0.0.1:5060\r\nFrom: <sip:alice@lab.test>\r\n"
            f"To: <sip:bob@lab.test>\r\nCall-ID: {CALL_ID}\r\nCSeq: {cseq}\r\n"
            f"Content-Type: application/sdp\r\nContent-Length: {len(body)}\r\n\r\n{body}").encode()

def show(who, data):
    lines = data.decode().split("\r\n")
    m = next((l for l in lines if l.startswith("m=audio")), "")
    print(f"{who}  {lines[0]:<32} {('SDP: ' + m) if m else ''}")

def bob():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(BOB)
    rtp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); rtp.bind(("127.0.0.1", 40002))
    while True:
        data, addr = s.recvfrom(4096)
        method = data.split(b" ")[0]
        if method == b"INVITE":
            s.sendto(msg("SIP/2.0 100 Trying", "1 INVITE"), addr)
            s.sendto(msg("SIP/2.0 180 Ringing", "1 INVITE"), addr)       # 对方手机开始响铃
            time.sleep(0.3)                                              # bob 拿起电话
            s.sendto(msg("SIP/2.0 200 OK", "1 INVITE", sdp(40002)), addr)
        elif method == b"ACK":
            rtp.settimeout(1)
            n = 0
            try:
                while True:
                    pkt, _ = rtp.recvfrom(2048); n += 1
            except socket.timeout:
                print(f"            （bob 的 RTP 端口 40002 收到 {n} 个语音包，序号 {struct.unpack('!H', pkt[2:4])[0]} 为最后一个）")
        elif method == b"BYE":
            s.sendto(msg("SIP/2.0 200 OK", "2 BYE"), addr)
            return

threading.Thread(target=bob, daemon=True).start()
time.sleep(0.2)
a = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); a.bind(ALICE); a.settimeout(3)
a.sendto(msg("INVITE sip:bob@lab.test SIP/2.0", "1 INVITE", sdp(40000)), BOB)
show("alice →", msg("INVITE sip:bob@lab.test SIP/2.0", "1 INVITE", sdp(40000)))
while True:
    data, _ = a.recvfrom(4096); show("      ← bob", data)
    if data.startswith(b"SIP/2.0 200"):
        break
a.sendto(msg("ACK sip:bob@lab.test SIP/2.0", "1 ACK"), BOB); print("alice →  ACK（三次握手完成，开始说话）")
rtp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
for seq in range(50):                                  # 1 秒语音：每 20 ms 一个包，按 SDP 里 bob 给的端口发
    hdr = struct.pack("!BBHII", 0x80, 0, seq, seq * 160, 0x1234)   # RTP 头：版本 2、编码 0(PCMU)、序号、时间戳、SSRC
    rtp.sendto(hdr + b"\xff" * 160, ("127.0.0.1", 40002)); time.sleep(0.02)
time.sleep(1.3)
a.sendto(msg("BYE sip:bob@lab.test SIP/2.0", "2 BYE"), BOB); print("alice →  BYE")
show("      ← bob", a.recvfrom(4096)[0])
```

我在本机实测的输出：

```text
alice →  INVITE sip:bob@lab.test SIP/2.0  SDP: m=audio 40000 RTP/AVP 0
      ← bob  SIP/2.0 100 Trying
      ← bob  SIP/2.0 180 Ringing
      ← bob  SIP/2.0 200 OK                   SDP: m=audio 40002 RTP/AVP 0
alice →  ACK（三次握手完成，开始说话）
            （bob 的 RTP 端口 40002 收到 50 个语音包，序号 49 为最后一个）
alice →  BYE
      ← bob  SIP/2.0 200 OK
```

运行时同时抓包 `sudo tcpdump -i lo -nn udp`，可以看到信令在 5060/5062 之间，语音在另一对端口。用 Wireshark 打开抓包文件，选「电话 → VoIP 通话」能直接画出呼叫时序图。

**练习**：把 bob 的 SDP 端口改成 40004（但它仍然在 40002 上收）。信令一切正常，语音包却一个都收不到——这就是现实中「电话能接通但没声音」的典型原因，大多是 NAT 后面 SDP 写错了地址。

**完成标准**

- [ ] 查到了一个域名的 MX、SPF、DMARC，并在一封真实邮件的原始内容里找到三项验证结果
- [ ] 用脚本完成 SMTP 对话，并做了信封 / 信纸不一致的实验
- [ ] SIP 模拟输出与上面一致，并复现了「接通但没声音」

### 自测题

1. 你的系统从云服务器发验证码邮件，用户都说在垃圾箱。按顺序列出你要检查的东西。
2. 为什么 SPF 和 DKIM 都通过了，一封冒充银行的邮件仍然可能让用户看到「发件人：某银行」？DMARC 怎么堵住它？
3. SIP 为什么要把语音和信令分开走？这对 NAT 和防火墙带来了什么麻烦？

**参考答案**

1. 发信 IP 是否在黑名单、有没有 PTR；SPF 是否包含这个 IP；是否做了 DKIM 签名；DMARC 是否对齐；最后是内容和发送频率。通常最省事的是改用专业发信服务，并按它的要求配好 DNS。
2. 攻击者可以用自己的域名合法通过 SPF 和 DKIM，而信纸上的 From 写银行的域名。DMARC 要求通过验证的域和 From 的域一致，不一致就按银行声明的策略拒收或进垃圾箱。
3. 信令需要经过服务器去找人、计费、鉴权，而语音对延迟敏感，尽量直达。代价是语音端口是临时协商的，防火墙不能预先放行；地址又写在应用层的 SDP 里，NAT 改写不到，所以需要 STUN / ICE / TURN 或 SBC。

---

[← 第 41 讲](lecture-41.md) · [第八部分：协议原理深入](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l42/) · [第 43 讲 →](../part09-security-kernel-sdn/lecture-43.md)
