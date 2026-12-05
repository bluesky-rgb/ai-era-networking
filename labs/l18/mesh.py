# 为 N 个节点生成全互联（full mesh）WireGuard 配置，并统计需要多少条对等关系
# 纯 Python 实现 X25519 生成密钥，不需要安装任何依赖
# 用法：python3 mesh.py 名字=公网IP 名字=公网IP ...   （在 NAT 后面、没有公网 IP 的节点写成「名字=」）
# 生成的接口叫 wg1、端口 51821，不会和第 17 讲的 wg0 冲突
import base64, os, sys

P = 2**255 - 19

def x25519(k, u):                       # RFC 7748 的标准算法
    k = int.from_bytes(k, "little")
    x1 = int.from_bytes(u, "little") & ((1 << 255) - 1)
    x2, z2, x3, z3, swap = 1, 0, x1, 1, 0
    for t in reversed(range(255)):
        kt = (k >> t) & 1
        swap ^= kt
        if swap:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = kt
        a, b = x2 + z2, x2 - z2
        aa, bb = a * a, b * b
        e = aa - bb
        c, d = x3 + z3, x3 - z3
        da, cb = d * a, c * b
        x3, z3 = (da + cb) ** 2 % P, x1 * (da - cb) ** 2 % P
        x2, z2 = aa * bb % P, e * (aa + 121665 * e) % P
    if swap:
        x2, z2 = x3, z3
    return (x2 * pow(z2, P - 2, P) % P).to_bytes(32, "little")

def keypair():
    k = bytearray(os.urandom(32))
    k[0] &= 248; k[31] &= 127; k[31] |= 64          # WireGuard 私钥的标准「钳位」
    pub = x25519(bytes(k), (9).to_bytes(32, "little"))
    return base64.b64encode(bytes(k)).decode(), base64.b64encode(pub).decode()

nodes = [arg.split("=") for arg in sys.argv[1:]] or [["vps", "203.0.113.100"], ["gw-a", "203.0.113.10"], ["gw-b", "203.0.113.20"], ["pc-a", ""]]
keys = {name: keypair() for name, _ in nodes}
for i, (name, ip) in enumerate(nodes, start=1):
    priv, _ = keys[name]
    lines = ["[Interface]", f"PrivateKey = {priv}", "ListenPort = 51821", ""]
    for j, (other, other_ip) in enumerate(nodes, start=1):
        if other != name:
            lines += ["[Peer]", f"# {other}", f"PublicKey = {keys[other][1]}"]
            if other_ip:                     # 对方有公网地址才写 Endpoint；没有的话，等它先连过来
                lines.append(f"Endpoint = {other_ip}:51821")
            lines += [f"AllowedIPs = 10.88.0.{j}/32", "PersistentKeepalive = 25", ""]
    open(f"{name}.conf", "w").write("\n".join(lines))
    open(f"{name}.sh", "w").write(
        "ip link add wg1 type wireguard\n"
        "wg setconf wg1 /wg1.conf\n"
        f"ip addr add 10.88.0.{i}/24 dev wg1\n"
        "ip link set wg1 up\n")
    print(f"已生成 {name}.conf 和 {name}.sh（网内地址 10.88.0.{i}）")

n = len(nodes)
print(f"\n{n} 个节点全互联需要 {n * (n - 1) // 2} 条对等关系；"
      f"如果是 100 个节点，就要 {100 * 99 // 2} 条，而且每加一个节点，所有节点的配置都要改")
