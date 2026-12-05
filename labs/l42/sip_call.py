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
