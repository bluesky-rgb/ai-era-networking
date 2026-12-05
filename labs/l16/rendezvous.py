# UDP 打洞的「介绍人」服务器（放在公网）：记下每个 peer 在公网上被看到的地址，再互相告知
import socket

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", 3478))
print("介绍人已启动：UDP 3478")
peers = {}   # 房间名 -> 第一个到达的 peer 的公网地址

while True:
    data, addr = sock.recvfrom(1024)
    room = data.decode().strip()
    print(f"{room}：收到来自 {addr[0]}:{addr[1]} 的登记")   # 这就是 NAT 之后的公网地址
    if room in peers and peers[room] != addr:
        other = peers.pop(room)
        sock.sendto(f"{addr[0]} {addr[1]}".encode(), other)   # 把对方地址告诉双方
        sock.sendto(f"{other[0]} {other[1]}".encode(), addr)
        print(f"{room}：已介绍 {other} <-> {addr}")
    else:
        peers[room] = addr
