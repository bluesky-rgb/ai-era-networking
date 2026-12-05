# 自己写一个 traceroute：每次把 TTL 加 1 发一个 UDP 包，看是谁回了「超时」
# 原理：路由器每转发一次就把 TTL 减 1，减到 0 时丢包并回一个 ICMP「超时」，里面带着它自己的地址
# 用法：sudo python3 traceroute.py <目标> [最大跳数]   （需要 root 权限才能收 ICMP）
import socket, sys, time

dest = socket.gethostbyname(sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1")
max_hops = int(sys.argv[2]) if len(sys.argv) > 2 else 30
port = 33434                                   # 传统 traceroute 用的目的端口，通常没人监听
print(f"traceroute 到 {dest}，最多 {max_hops} 跳")

for ttl in range(1, max_hops + 1):
    recv = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP)
    recv.settimeout(2)
    send = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    send.setsockopt(socket.IPPROTO_IP, socket.IP_TTL, ttl)
    start = time.perf_counter()
    send.sendto(b"probe", (dest, port + ttl))
    hop, kind, code = None, None, None
    try:
        while True:
            data, addr = recv.recvfrom(1024)
            icmp_type, icmp_code = data[20], data[21]          # 跳过 20 字节 IP 头
            inner_dst = socket.inet_ntoa(data[44:48])          # ICMP 里附带的「原始包」的目的地址
            if inner_dst == dest and icmp_type in (11, 3):     # 11 = TTL 超时，3 = 目的不可达
                hop, kind, code = addr[0], icmp_type, icmp_code
                break
    except socket.timeout:
        pass
    rtt = (time.perf_counter() - start) * 1000
    print(f"{ttl:2d}  {hop or '*':15s}  {f'{rtt:.1f} ms' if hop else ''}")
    send.close(); recv.close()
    if kind == 3 and hop == dest:               # 目的地自己回了「端口不可达」，说明已经到了
        print("已到达目的地")
        break
    if kind == 3:                               # 中途有设备回「不可达」，通常是被防火墙或策略拦下
        print(f"被 {hop} 拦下（目的不可达，代码 {code}）")
        break
