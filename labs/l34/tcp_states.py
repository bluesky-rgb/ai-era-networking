# 观察一条 TCP 连接的状态变化：读 Linux 的 /proc/net/tcp，看握手、关闭过程中两端各处于什么状态
# 不需要 root；在 Linux（或 Docker 容器、WSL2）里运行。macOS 没有 /proc，可用 netstat -an 代替观察
import socket, time

STATES = {1: "ESTABLISHED", 2: "SYN_SENT", 3: "SYN_RECV", 4: "FIN_WAIT1", 5: "FIN_WAIT2",
          6: "TIME_WAIT", 7: "CLOSE", 8: "CLOSE_WAIT", 9: "LAST_ACK", 10: "LISTEN", 11: "CLOSING"}
PORT = 45678

def show(step):
    rows = []
    for line in open("/proc/net/tcp").readlines()[1:]:
        f = line.split()
        lport, rport = int(f[1].split(":")[1], 16), int(f[2].split(":")[1], 16)
        if PORT in (lport, rport):
            who = "服务端" if lport == PORT else "客户端"
            rows.append(f"{who}（本地端口 {lport}）: {STATES[int(f[3], 16)]}")
    print(f"\n【{step}】")
    for r in sorted(rows):
        print("   ", r)

srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", PORT)); srv.listen()
show("1. 服务端 listen() 之后")

cli = socket.create_connection(("127.0.0.1", PORT))   # 内核完成三次握手
conn, _ = srv.accept()
show("2. 三次握手完成")

cli.close(); time.sleep(0.2)                           # 客户端先关：发 FIN
show("3. 客户端先 close()：它发了 FIN，服务端回了 ACK")

conn.close(); time.sleep(0.2)                          # 服务端也关：发 FIN
show("4. 服务端也 close()：主动关闭的一方进入 TIME_WAIT")
srv.close()
