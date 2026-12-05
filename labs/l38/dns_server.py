# 极简「权威 DNS 服务器」：只认识 lab.test 这个域，回答 A 记录；其余域名回答「不存在」（NXDOMAIN）
# 用法：python3 dns_server.py   （监听 UDP 5353，避免和系统的 53 端口冲突）
import socket, struct

ZONE = {"www.lab.test": "203.0.113.100", "api.lab.test": "203.0.113.101"}
TTL = 60

def parse_name(data, off):
    labels = []
    while data[off]:
        n = data[off]
        labels.append(data[off + 1: off + 1 + n].decode())
        off += n + 1
    return ".".join(labels), off + 1

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", 5353))
print("DNS 服务器监听 UDP 5353，负责 lab.test")
while True:
    data, addr = sock.recvfrom(512)
    tid, flags = struct.unpack("!HH", data[:4])
    name, end = parse_name(data, 12)
    qtype, qclass = struct.unpack("!HH", data[end:end + 4])
    question = data[12:end + 4]
    ip = ZONE.get(name.lower()) if qtype == 1 else None
    rcode = 0 if ip else 3                                   # 0 = 成功，3 = 域名不存在
    header = struct.pack("!HHHHHH", tid, 0x8400 | rcode, 1, 1 if ip else 0, 0, 0)   # 0x8400：这是回答，且我是权威
    answer = b""
    if ip:   # 0xC00C 是「压缩指针」：名字和问题部分的第 12 字节处相同，不用再写一遍
        answer = struct.pack("!HHHIH", 0xC00C, 1, 1, TTL, 4) + socket.inet_aton(ip)
    sock.sendto(header + question + answer, addr)
    print(f"{addr[0]} 问 {name}（类型 {qtype}）→ {ip or 'NXDOMAIN'}")
