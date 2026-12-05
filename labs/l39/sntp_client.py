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
