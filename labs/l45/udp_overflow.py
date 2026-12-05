# UDP 接收缓冲区溢出：接收方处理得慢，发送方「突发」或「持续」地发，看缓冲区大小对丢包的影响
# 用法：python3 udp_overflow.py            （两种发送模式 × 3 种接收缓冲区大小）
import socket, threading, time
from netcounters import snapshot, diff

N, SIZE = 20000, 1000

def run(rcvbuf, burst):
    r = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    r.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, rcvbuf)      # 内核会翻倍（含管理开销），但不超过 rmem_max 的 2 倍
    r.bind(("127.0.0.1", 0)); r.settimeout(0.5); port = r.getsockname()[1]
    got = 0
    def receiver():
        nonlocal got
        try:
            while True:
                r.recv(2048); got += 1
                if got % 50 == 0: time.sleep(0.001)                 # 模拟应用处理慢：每 50 个包歇 1 ms
        except socket.timeout:
            pass
    th = threading.Thread(target=receiver); th.start()
    before = snapshot()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for i in range(N):
        s.sendto(b"x" * SIZE, ("127.0.0.1", port))
        if burst and i % 2000 == 1999:
            time.sleep(0.3)                                         # 突发模式：每 2000 个包停 0.3 秒，给接收方喘息
    th.join(); after = snapshot()
    d = diff(before, after, ["Udp.RcvbufErrors", "Udp.InDatagrams", "Udp.InErrors"])
    real = r.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)
    print(f"请求 {rcvbuf // 1024:>5} KB（内核实给 {real // 1024:>5} KB）：发 {N}，应用收到 {got:>5}，"
          f"丢 {N - got:>5}；内核计数 RcvbufErrors +{d.get('Udp.RcvbufErrors', 0)}")

for burst in (True, False):
    print("\n== 突发流量（每 2000 包停 0.3 秒）==" if burst else "\n== 持续超载（一口气发完）==")
    for kb in (64, 1024, 8192):
        run(kb * 1024, burst)
print("\n内核允许的上限 net.core.rmem_max =", open("/proc/sys/net/core/rmem_max").read().strip(), "字节")
