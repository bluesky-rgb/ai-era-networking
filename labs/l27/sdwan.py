# 极简 SD-WAN：持续探测两条线路的延迟和丢包，自动把业务流量切到更好的那条
# 在第 19 讲配好双线的 gw-a 上运行：docker cp sdwan.py gw-a:/ && docker exec -it gw-a python3 /sdwan.py
import re, subprocess, time

TARGET = "100.100.100.100/32"                       # 要调度的业务地址
PATHS = {                                           # 线路名：(出接口, 探测对象, 下一跳)
    "ISP1": ("eth0", "203.0.113.100", "203.0.113.100"),
    "ISP2": ("eth2", "198.51.100.100", "198.51.100.100"),
}
HYSTERESIS = 20                                     # 新线路要好出 20 分才切换，避免来回抖动

def measure(iface, host):
    out = subprocess.run(["ping", "-c", "5", "-i", "0.2", "-W", "1", "-I", iface, host],
                         capture_output=True, text=True).stdout
    loss = re.search(r"([\d.]+)% packet loss", out)
    avg = re.search(r"= [\d.]+/([\d.]+)/", out)
    loss = float(loss.group(1)) if loss else 100.0
    rtt = float(avg.group(1)) if avg else 9999.0
    return rtt, loss, rtt + loss * 10               # 打分：每 1% 丢包折算成 10 毫秒

current = None
while True:
    scores = {}
    for name, (iface, host, _) in PATHS.items():
        rtt, loss, score = measure(iface, host)
        scores[name] = score
        print(f"{name}: 延迟 {rtt:.1f} ms，丢包 {loss:.0f}%，得分 {score:.0f}", end="   ")
    best = min(scores, key=scores.get)
    if current is None or (best != current and scores[best] + HYSTERESIS < scores[current]):
        subprocess.run(["ip", "route", "replace", TARGET, "via", PATHS[best][2]])
        print(f"\n>>> 业务流量切换到 {best}", end="")
        current = best
    print()
    time.sleep(2)
