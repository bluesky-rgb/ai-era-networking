# 手写 DNS 查询：自己拼出查询报文、发 UDP、解析回答，和 dig 做的事一样
# 用法：python3 dns_query.py <域名> [DNS 服务器] [端口]
import random, socket, struct, sys, time

name = sys.argv[1] if len(sys.argv) > 1 else "www.lab.test"
server = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
port = int(sys.argv[3]) if len(sys.argv) > 3 else 5353

tid = random.randint(0, 65535)                                  # 事务 ID：用来把回答和问题对上
header = struct.pack("!HHHHHH", tid, 0x0100, 1, 0, 0, 0)        # 0x0100：请求递归
qname = b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0"
query = header + qname + struct.pack("!HH", 1, 1)               # 类型 A，类别 IN

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(3)
t = time.perf_counter()
s.sendto(query, (server, port))
data, _ = s.recvfrom(512)
ms = (time.perf_counter() - t) * 1000

rid, flags, qd, an, ns, ar = struct.unpack("!HHHHHH", data[:12])
assert rid == tid, "事务 ID 对不上，可能是伪造的回答"
print(f"查询 {name}，用时 {ms:.1f} ms，返回码 {flags & 0xF}（0=成功，3=不存在），权威回答：{bool(flags & 0x0400)}")
off = 12 + len(qname) + 4                                       # 跳过问题部分
for _ in range(an):
    if data[off] & 0xC0 == 0xC0:                                # 压缩指针，占 2 字节
        off += 2
    else:
        while data[off]:
            off += data[off] + 1
        off += 1
    rtype, rclass, ttl, rdlen = struct.unpack("!HHIH", data[off:off + 10])
    rdata = data[off + 10: off + 10 + rdlen]
    if rtype == 1:
        print(f"  A 记录：{socket.inet_ntoa(rdata)}，TTL {ttl} 秒")
    off += 10 + rdlen
