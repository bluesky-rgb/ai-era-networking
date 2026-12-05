# 局域网主机发现：向网段里每个地址发一个 UDP 包，逼系统先做 ARP 查询，再读 ARP 表看谁回应了
# 原理：同一网段内发包前必须先用 ARP 问到对方的 MAC，能回 ARP 的就是在线的主机（防火墙挡不住 ARP）
# 用法：python3 discover.py 192.168.10.0/24
import ipaddress, socket, sys, time

net = ipaddress.ip_network(sys.argv[1] if len(sys.argv) > 1 else "192.168.10.0/24", strict=False)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
for ip in net.hosts():
    try:
        s.sendto(b"", (str(ip), 9))            # 端口 9（discard），内容不重要，目的是触发 ARP
    except OSError:
        pass
time.sleep(3)                                  # 等 ARP 回应

print(f"{'IP 地址':16} {'MAC 地址':18} 网卡")
found = 0
for line in open("/proc/net/arp").readlines()[1:]:
    ip, _, flags, mac, _, dev = line.split()
    if flags != "0x0" and ipaddress.ip_address(ip) in net:   # 0x0 表示 ARP 没有得到回应
        print(f"{ip:16} {mac:18} {dev}")
        found += 1
print(f"{net} 中发现 {found} 台在线主机（不含本机）")
