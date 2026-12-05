# 内核网络计数器「前后对比」：把 /proc 里散落的几百个计数器拍两次快照，只打印变化了的那些
# 用法：python3 netcounters.py <秒数>        或在别的程序里 import 后用 snapshot() / diff()
import sys, time

def snapshot():
    snap = {}
    for path in ("/proc/net/snmp", "/proc/net/netstat"):          # 协议层：IP/TCP/UDP 的各种计数
        lines = open(path).read().split("\n")
        for head, vals in zip(lines[0::2], lines[1::2]):
            if head:
                proto, names = head.split(":")[0], head.split()[1:]
                for n, v in zip(names, vals.split()[1:]):
                    snap[f"{proto}.{n}"] = int(v)
    for line in open("/proc/net/dev").readlines()[2:]:            # 网卡层：每块网卡收发、错误、丢弃
        name, rest = line.split(":"); v = rest.split()
        for i, n in ((0, "rx_bytes"), (1, "rx_packets"), (3, "rx_drop"), (8, "tx_bytes"), (11, "tx_drop")):
            snap[f"dev.{name.strip()}.{n}"] = int(v[i])
    for cpu, line in enumerate(open("/proc/net/softnet_stat")):  # 软中断层：每个 CPU 处理了多少包、因队列满丢了多少
        v = [int(x, 16) for x in line.split()]
        snap[f"softnet.cpu{cpu}.processed"], snap[f"softnet.cpu{cpu}.dropped"], snap[f"softnet.cpu{cpu}.squeezed"] = v[0], v[1], v[2]
    return snap

def diff(a, b, keys=None):
    return {k: b[k] - a[k] for k in b if k in a and b[k] != a[k] and (not keys or any(s in k for s in keys))}

if __name__ == "__main__":
    a = snapshot(); time.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 5); b = snapshot()
    for k, v in sorted(diff(a, b).items()):
        print(f"{k:45} +{v}")
