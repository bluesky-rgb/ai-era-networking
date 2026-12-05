# 第 46 讲：eBPF 与 XDP——在内核里运行你自己的代码

**实践目标：不装任何额外工具，用纯 Python 手写一段 eBPF 字节码，交给内核校验器检查，挂到网卡收包的最早位置：按协议统计包数，并把发往 UDP 7777 的包直接丢掉；再故意删掉边界检查，亲眼看校验器拒绝它。**

**核心问题：想在内核里加一个功能（统计、过滤、负载均衡），以前要么改内核重新编译，要么写内核模块——一出错整台机器崩溃。eBPF 是怎么做到「随时插入代码、又不会把内核搞挂」的？**

### 使用场景

- **观测**：不改任何应用，统计每个连接的重传、延迟、哪个进程在发包（bpftrace、BCC 工具集，以及很多云原生监控产品）
- **高性能过滤与 DDoS 防护**：XDP 在网卡驱动收到包的那一刻就处理，比 iptables 早得多，单核每秒可丢弃上千万个包。大型 CDN 和云厂商用它挡住第 43 讲那类洪水
- **负载均衡**：Facebook 的 Katran、Cilium 的 kube-proxy 替代方案都用 eBPF 在内核里直接改写目的地址并转发，省掉 iptables 里成千上万条规则的逐条匹配（第 22 讲）
- **容器网络与安全策略**：Cilium 用 eBPF 实现 K8s 的网络、策略和可观测性

### 交互流程

一个 eBPF 程序从写出来到运行：

1. **编写**：通常用受限的 C 写，由 clang 编译成 eBPF 字节码（一种 11 个寄存器、64 位的精简指令集）；本讲为了看清每一步，直接手写字节码
2. **创建 map**：map 是内核里的键值表，是 eBPF 程序和用户态程序交换数据的唯一通道（计数、配置、黑名单都放这里）
3. **加载**：通过 `bpf()` 系统调用把字节码交给内核。**校验器**逐条模拟执行所有可能的路径，确认：
   - 不会访问越界的内存（读包之前必须先比较 `data + 长度 <= data_end`）
   - 没有无限循环，一定能在有限步内结束
   - 只调用允许的辅助函数，寄存器在使用前都被正确赋值 任何一条不满足，直接拒绝加载——这就是 eBPF 不会把内核搞挂的原因
4. **JIT 编译**：通过校验的字节码被翻译成本机机器码，运行速度接近原生内核代码
5. **挂载**：挂到某个**钩子**上——XDP（网卡驱动收包处）、TC（协议栈出入口）、socket、kprobe / tracepoint（任意内核函数或事件）等
6. **运行与交互**：每来一个包（或每发生一次事件），程序就执行一次；用户态程序随时读写 map 获取统计、下发规则

**XDP 程序的返回值决定包的命运**：`XDP_DROP` 丢弃、`XDP_PASS` 交给正常协议栈、`XDP_TX` 从同一块网卡原路弹回、`XDP_REDIRECT` 转到别的网卡、CPU 或 AF\_XDP 用户态 socket。

### 关键机制

**钩子的位置决定能做什么**

| 钩子 | 位置 | 典型用途 |
| --- | --- | --- |
| XDP | 网卡驱动刚收到包，还没分配内核的 skb 结构 | DDoS 丢弃、四层负载均衡；最快，但只能处理接收方向 |
| TC（流量控制） | 协议栈入口和出口 | 收发两个方向都能改包、重定向；容器网络常用 |
| socket 过滤 / sockops | 某个 socket 上 | tcpdump 的过滤就是 socket 过滤的前身；按连接调参 |
| kprobe / tracepoint | 任意内核函数入口或预定义事件 | 观测：重传、丢包原因、延迟分布 |
| cgroup | 一组进程的网络操作 | 按容器限制可以连哪些地址 |

- **为什么 XDP 这么快**：它在内核为包分配管理结构（skb）、做 GRO、过 netfilter 之前就运行（第 45 讲接收路径的第 1–2 步之间）。丢弃一个包几乎不花任何代价
- **XDP 的三种运行模式**：网卡驱动原生支持（最快）、网卡硬件卸载（极少数智能网卡）、通用模式（任何网卡都能用，包括本讲的 lo，但速度没有优势，适合学习和测试）
- **和 DPDK 的区别**：DPDK 把整块网卡从内核手里拿走，完全由用户态程序处理；XDP 只处理你关心的那部分包，其余照常交给内核协议栈，SSH、监控这些照样工作
- **eBPF 不只是网络**：同一套机制还用于性能分析、安全审计、调度。在网络排障中最常用的是观测类工具，例如：

```bash
# 以下需要安装 bpftrace，并以 root 运行（未在本机实测）
bpftrace -e 'tracepoint:tcp:tcp_retransmit_skb { @[ntop(args->daddr)] = count(); }'     # 按目的地址统计重传
bpftrace -e 'tracepoint:skb:kfree_skb { @[args->reason] = count(); }'                   # 内核丢包，按原因统计（较新内核）
bpftrace -e 'kprobe:tcp_connect { @[comm] = count(); }'                                 # 哪些进程在发起 TCP 连接
```

### 动手实践

**用纯 Python 加载一个 XDP 程序**。脚本里有一个十几行的「汇编器」，每个函数生成一条 8 字节的 eBPF 指令；程序先做边界检查，再读以太网类型、IP 协议号、UDP 目的端口，在 map 里计数，发往 7777 的返回 `XDP_DROP`。整个实验在 `unshare -n` 创建的隔离网络命名空间里，挂在那个命名空间自己的 lo 上，退出即消失。需要 root、x86\_64 架构、Linux 5.9 以上内核。存为 `xdp_lab.py`：

```python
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
```

```bash
sudo unshare -n python3 xdp_lab.py
sudo unshare -n python3 xdp_lab.py --unsafe
```

我在本机（Linux 6.18）实测的输出：

```text
校验通过，程序共 41 条指令
已挂到 lo 上

发往 UDP 7778 的 20 个包，应用收到： 20
发往 UDP 7777 的 20 个包，应用收到： 0

从用户态读内核里的 map：
  TCP        2
  UDP        40
  ICMP       0
  被 XDP 丢弃   20
```

加 `--unsafe`（去掉第一次边界检查）后：

```text
内核校验器拒绝了这个程序：
3: (69) r5 = *(u16 *)(r2 +12)
invalid access to packet, off=12 size=2, R2(id=0,off=12,r=0)
R2 offset is outside of the packet
```

读法：

- 发往 7777 的包在 XDP 层就被丢了，应用一个也没收到；UDP 共计数 40，说明两组包都经过了程序，只有 7777 那组被判了 `XDP_DROP`。TCP 的 2 个包是脚本最后那次连接失败的 SYN 和 RST
- 校验器的报错精确到第 3 条指令：它算出 r2 指向的包「已证明可读的长度」是 `r=0`，你却要从偏移 12 读 2 个字节
- 我写这个实验时还踩到一个更隐蔽的坑：第一版只在开头做了一次边界检查，在 map 查询（函数调用）之后重新取 `data` 再读包，也被拒绝了。原因是函数调用会冲掉 r1–r5，重新取到的指针被当成「未经证明」的新指针。所以脚本里第二次又检查了一遍——这正是校验器「逐条跟踪每个寄存器状态」的体现

**进一步练习**：

- 把丢弃的端口改成 7778，或者改成「丢掉所有 ICMP」（协议号 1），然后在脚本末尾加一行 `os.system("ping -c 3 -W 1 127.0.0.1")` 验证。验证必须放在脚本里：脚本一退出，挂载链接随之关闭，XDP 程序就自动卸下了
- 在装了 clang 和 libbpf 的机器上，用 C 写出同样的逻辑并用 `ip link set dev <网卡> xdpgeneric obj prog.o sec xdp` 加载，对比 `llvm-objdump -d prog.o` 反汇编出来的指令和本讲手写的有什么异同
- 用上面的 bpftrace 单行命令，在跑第 34 讲的丢包实验时统计重传

**完成标准**

- [ ] `xdp_lab.py` 两种模式的输出和上面一致，能逐行解释
- [ ] 能说清 XDP、TC、kprobe 三种钩子分别在包路径（或内核）的什么位置、各适合做什么
- [ ] 能解释校验器为什么能保证程序「不会把内核搞挂」，以及它带来的限制

### 自测题

1. 同样是丢掉 UDP 7777 的包，用 XDP 和用 nftables 规则有什么区别？什么场景必须用 XDP？
2. eBPF 程序和用户态程序之间怎么交换数据？本讲的计数是怎么从内核传到 Python 的？
3. 为什么校验器要拒绝无限循环？这对 eBPF 程序的写法有什么影响？

**参考答案**

1. XDP 在驱动收包时就丢，内核还没为包分配任何结构；nftables 要等包走到 netfilter 钩子，前面的开销都付过了。面对每秒上千万包的洪水，只有 XDP（或硬件）扛得住；普通的访问控制用 nftables 更方便、能力更全（连接状态、NAT 等）。
2. 通过 map。程序在内核里对 map 做原子加，用户态用 `bpf(BPF_MAP_LOOKUP_ELEM)` 系统调用按键读取；反过来，用户态写 map 也能给程序下发配置（如黑名单）。
3. 程序运行在内核的收包路径里，一旦不结束整台机器就卡死，所以校验器必须能证明它一定在有限步内结束。程序只能用有上限的循环，复杂逻辑要拆成多个程序串起来（尾调用），大块状态放进 map。

---

[← 第 45 讲](lecture-45.md) · [第九部分：安全攻防、内核与可编程网络](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l46/) · [第 47 讲 →](lecture-47.md)
