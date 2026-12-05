# 不装任何工具、纯 Python 加载一个 eBPF/XDP 程序：在网卡收包的最早位置按协议计数，并丢掉发往 UDP 7777 的包
# 用法（需要 root）：unshare -n python3 xdp_lab.py            ← 在隔离的网络命名空间里挂到它自己的 lo 上
#                   unshare -n python3 xdp_lab.py --unsafe   ← 去掉边界检查，看内核校验器怎么拒绝它
import ctypes, fcntl, os, socket, struct, sys

libc = ctypes.CDLL(None, use_errno=True)
def bpf(cmd, attr: bytes):
    buf = ctypes.create_string_buffer(attr, 128)
    r = libc.syscall(321, cmd, buf, 128)                        # 321 = x86_64 上的 bpf() 系统调用号
    return r, buf

# ---- 一个极简的 eBPF 汇编器：每条指令 8 字节（操作码、目的/源寄存器、偏移、立即数）----
# 跳转指令可以写成 ("PASS", 指令)，最后统一把偏移回填成「跳到放行那一段」
def ins(op, dst=0, src=0, off=0, imm=0): return [struct.pack("<BBhi", op, dst | src << 4, off, imm)]
def mov_r(d, s):      return ins(0xbf, d, s)                    # d = s
def mov_i(d, i):      return ins(0xb7, d, 0, 0, i)              # d = 立即数
def add_i(d, i):      return ins(0x07, d, 0, 0, i)              # d += 立即数
def ldx(size, d, s, off): return ins({1: 0x71, 2: 0x69, 4: 0x61, 8: 0x79}[size], d, s, off)   # d = *(size*)(s+off)
def stx_w(d, s, off): return ins(0x63, d, s, off)               # *(u32*)(d+off) = s
def jgt_pass(d, s):   return [("PASS", 0x2d, d, s, 0)]          # if d > s: 跳到「放行」
def jne_pass(d, i):   return [("PASS", 0x55, d, 0, i)]          # if d != 立即数: 跳到「放行」
def jeq_i(d, i, off): return ins(0x15, d, 0, off, i)            # if d == 立即数: 往后跳 off 条
def call(n):          return ins(0x85, 0, 0, 0, n)              # 调用内核提供的辅助函数
def exit_():          return ins(0x95)
def atomic_add(d, s): return ins(0xdb, d, s, 0, 0)              # *(u64*)d += s（原子操作，多核同时计数也不会错）
def ld_map(d, fd):    return ins(0x18, d, 1, 0, fd) + ins(0)    # 两条指令宽：把 map 的 fd 装进寄存器，加载时内核换成真指针

XDP_DROP, XDP_PASS, DROP_KEY = 1, 2, 255

def program(map_fd, safe=True):
    count = lambda: (stx_w(10, 5, -4) + ld_map(1, map_fd) + mov_r(2, 10) + add_i(2, -4)   # 以 r5 为键
                     + call(1)                                  # bpf_map_lookup_elem：返回值的地址或 NULL
                     + jeq_i(0, 0, 2) + mov_i(1, 1) + atomic_add(0, 1))                   # 找到了就 +1
    p = mov_r(6, 1) + ldx(4, 2, 6, 0) + ldx(4, 3, 6, 4)        # r6 = ctx；r2 = data，r3 = data_end
    if safe:                                                   # 校验器要求：读包之前必须证明不会越界
        p += mov_r(4, 2) + add_i(4, 42) + jgt_pass(4, 3)       # 以太网 14 + IP 20 + UDP 8 = 42 字节
    p += ldx(2, 5, 2, 12) + jne_pass(5, 0x0008)                # 以太网类型不是 IPv4（网络字节序 0x0800）就放行
    p += ldx(1, 5, 2, 23) + count()                            # r5 = IP 头里的协议号，按协议计数
    p += ldx(4, 2, 6, 0) + ldx(4, 3, 6, 4)                     # 函数调用会冲掉 r1–r5：重新取 data / data_end
    p += mov_r(4, 2) + add_i(4, 42) + jgt_pass(4, 3)           # ……也就要重新证明一次不越界
    p += ldx(1, 5, 2, 23) + jne_pass(5, 17)                    # 不是 UDP 就放行
    p += ldx(2, 5, 2, 36) + jne_pass(5, 0x611E)                # 目的端口不是 7777（网络字节序 0x1E61）就放行
    p += mov_i(5, DROP_KEY) + count() + mov_i(0, XDP_DROP) + exit_()
    pass_at = len(p)
    p += mov_i(0, XDP_PASS) + exit_()
    return b"".join(x if isinstance(x, bytes) else
                    struct.pack("<BBhi", x[1], x[2] | x[3] << 4, pass_at - i - 1, x[4]) for i, x in enumerate(p))

def lo_up():
    s = socket.socket(); ifr = struct.pack("16sH", b"lo", 0)
    flags = struct.unpack("16sH", fcntl.ioctl(s, 0x8913, ifr))[1]
    fcntl.ioctl(s, 0x8914, struct.pack("16sH", b"lo", flags | 1))

lo_up()
r, _ = bpf(0, struct.pack("<IIII", 2, 4, 8, 256))             # BPF_MAP_CREATE：数组 map，键 4 字节、值 8 字节、256 项
assert r > 0, os.strerror(ctypes.get_errno()); map_fd = r

code = program(map_fd, safe="--unsafe" not in sys.argv)
lic, log = ctypes.create_string_buffer(b"GPL"), ctypes.create_string_buffer(65536)
code_buf = ctypes.create_string_buffer(code, len(code))
attr = struct.pack("<IIQQIIQII16sII", 6, len(code) // 8, ctypes.addressof(code_buf), ctypes.addressof(lic),
                   1, len(log), ctypes.addressof(log), 0, 0, b"lab_xdp", 0, 37)   # 程序类型 6 = XDP，挂载类型 37 = BPF_XDP
prog_fd, _ = bpf(5, attr)                                      # BPF_PROG_LOAD：内核校验器在这里逐条检查
if prog_fd < 0:
    print("内核校验器拒绝了这个程序：")
    print("\n".join(log.value.decode().strip().split("\n")[-4:]))
    sys.exit()
print(f"校验通过，程序共 {len(code) // 8} 条指令")
link, _ = bpf(28, struct.pack("<IIII", prog_fd, socket.if_nametoindex("lo"), 37, 0))   # BPF_LINK_CREATE：挂到 lo
assert link > 0, os.strerror(ctypes.get_errno())
print("已挂到 lo 上\n")

def recv_count(port, n=20):
    r = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); r.bind(("127.0.0.1", port)); r.settimeout(0.3)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for _ in range(n): s.sendto(b"hello", ("127.0.0.1", port))
    got = 0
    try:
        while True: r.recv(100); got += 1
    except socket.timeout:
        return got

print("发往 UDP 7778 的 20 个包，应用收到：", recv_count(7778))
print("发往 UDP 7777 的 20 个包，应用收到：", recv_count(7777))
try: socket.create_connection(("127.0.0.1", 9), timeout=0.3)    # 再制造一点 TCP 流量（没人监听，会被 RST）
except OSError: pass

def lookup(key):
    k, v = ctypes.create_string_buffer(struct.pack("<I", key)), ctypes.create_string_buffer(8)
    bpf(1, struct.pack("<IIQQQ", map_fd, 0, ctypes.addressof(k), ctypes.addressof(v), 0))   # BPF_MAP_LOOKUP_ELEM
    return struct.unpack("<Q", v.raw)[0]
print("\n从用户态读内核里的 map：")
for key, name in ((6, "TCP"), (17, "UDP"), (1, "ICMP"), (DROP_KEY, "被 XDP 丢弃")):
    print(f"  {name:10} {lookup(key)}")
