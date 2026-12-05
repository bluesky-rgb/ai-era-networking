# 组播发送方：发一次，组里所有成员都能收到，发送方不用知道有多少接收者
# 用法：python3 mcast_send.py [本机网卡 IP] [TTL]
import socket, sys, time

GROUP, PORT = "239.1.1.1", 5007
iface = sys.argv[1] if len(sys.argv) > 1 else "0.0.0.0"
ttl = int(sys.argv[2]) if len(sys.argv) > 2 else 1     # TTL=1 表示只在本网段，不过路由器
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, ttl)
s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(iface))
for i in range(5):
    s.sendto(f"第 {i} 条行情".encode(), (GROUP, PORT))
    time.sleep(0.5)
print("发送完毕")
