# UDP 打洞的 peer：先向介绍人登记，拿到对方的公网地址后互相「打洞」，然后直接通信
# 用法：python3 peer.py <介绍人 IP> <房间名> <我的名字>
import socket, sys, time

server, room, me = sys.argv[1], sys.argv[2], sys.argv[3]
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", 40000 if len(sys.argv) < 5 else int(sys.argv[4])))
sock.sendto(room.encode(), (server, 3478))
ip, port = sock.recvfrom(1024)[0].decode().split()
other = (ip, int(port))
print(f"介绍人说：对方的公网地址是 {ip}:{port}，开始打洞")

sock.settimeout(1)
got = 0
for i in range(10):
    sock.sendto(f"来自 {me} 的第 {i} 个包".encode(), other)   # 向外发包，在自家 NAT 上「打开」一个口子
    try:
        while True:
            data, addr = sock.recvfrom(1024)
            print(f"  收到 {addr[0]}:{addr[1]}：{data.decode()}")
            got += 1
    except socket.timeout:
        pass
print("打洞成功，可以直接通信" if got else "没收到对方的包，打洞失败（可能是对称型 NAT）")
