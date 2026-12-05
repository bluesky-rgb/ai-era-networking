# 组播接收方：加入组 239.1.1.1，收发给这个组的所有消息
# 用法：python3 mcast_recv.py [本机网卡 IP]
import socket, struct, sys

GROUP, PORT = "239.1.1.1", 5007
iface = sys.argv[1] if len(sys.argv) > 1 else "0.0.0.0"
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("", PORT))
# 加入组播组：内核会发 IGMP 报告，告诉交换机/路由器「这个口有人要这个组的数据」
s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, struct.pack("4s4s", socket.inet_aton(GROUP), socket.inet_aton(iface)))
print(f"已加入组 {GROUP}，等待消息")
while True:
    data, addr = s.recvfrom(1024)
    print(f"来自 {addr[0]}：{data.decode()}")
