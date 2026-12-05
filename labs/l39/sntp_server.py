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
