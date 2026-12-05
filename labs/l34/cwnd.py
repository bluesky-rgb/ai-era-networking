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
