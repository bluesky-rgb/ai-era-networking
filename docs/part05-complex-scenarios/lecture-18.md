# 第 18 讲：VPN（二）——Mesh VPN、IPsec 与各类 VPN 对比

**实践目标：用一个零依赖的 Python 脚本生成 4 个节点的全互联 WireGuard 网络并部署，其中一个节点躲在 NAT 后面；亲身体会「手工维护 mesh」的痛苦，从而理解 Tailscale 这类产品到底加了什么。**

**核心问题：为什么有了 WireGuard，还需要 Tailscale、ZeroTier 这些产品？** 因为节点一多，密钥分发、地址变化、NAT 穿透、访问权限都没法靠手工维护。

### 核心概念

**常见 VPN 类型**：

| 类型 | 工作方式 | 优点 | 缺点 | 典型场景 |
| --- | --- | --- | --- | --- |
| IPsec（IKEv2） | 在 IP 层加密，IKE 协商密钥 | 标准成熟，各家防火墙和云厂商都支持 | 配置复杂，调试难 | 企业站点互联、公司机房连云 |
| SSL VPN（OpenVPN 等） | 把流量放进 TLS 里，可走 TCP 443 | 容易穿过严格的防火墙 | 走 TCP 时，里外两层 TCP 会互相干扰重传 | 员工远程办公 |
| WireGuard | 固定算法，UDP，公钥即身份 | 简单、快、代码量小 | 只管隧道，不管密钥分发和权限 | 第 17 讲的两种场景 |
| Mesh VPN（Tailscale、ZeroTier、Headscale 等） | 控制服务器分发公钥和地址，节点之间尽量打洞直连，失败走中继 | 加节点只需登录，自动穿透 NAT | 依赖控制服务器 | 跨地、跨云、跨家庭的设备组网 |

**Mesh VPN = 你已经学过的四件事组合在一起**：WireGuard 加密隧道（第 17 讲）+ 控制服务器分发密钥和权限 + UDP 打洞（第 16 讲）+ 中继兜底（第 15 讲）。

**VPN 和代理的区别**：VPN 工作在 IP 层，整台机器的所有程序都能用；HTTP/SOCKS 代理工作在应用层，程序要主动配置才会走。

### 类比：一个群的通讯录

手工 mesh 像每个人自己维护一本所有人的通讯录，有人换了电话或新人加入，就要通知所有人改。Mesh VPN 的控制服务器就是群管理员：统一维护通讯录和权限，大家自动同步，但聊天内容直接在两人之间传，不经过管理员。

### 和 AI 的关系

- 很多团队用 Mesh VPN 把办公室的工作站、云上的 GPU 实例和笔记本连在一起，不必给 GPU 机器开公网端口
- 企业自建机房连云上训练集群，则更常用 IPsec 或专线

### 动手实践

**第一步：生成配置**。存为 `mesh.py`。它用纯 Python 实现了 WireGuard 用的 X25519 密钥算法，不需要安装任何东西；我用 Python 的 cryptography 库核对过它生成的公钥。

```python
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
```

**第二步：部署并验证**（在一个单独的空目录里运行，以免和其他脚本重名）：

```bash
python3 mesh.py                     # 默认生成 vps、gw-a、gw-b 和在 NAT 后面的 pc-a
for n in vps gw-a gw-b pc-a; do
  docker cp $n.conf $n:/wg1.conf && docker cp $n.sh $n:/wg1.sh && docker exec $n sh /wg1.sh
done

docker exec gw-b ping -c 2 -W 1 10.88.0.4     # gw-b 主动找 pc-a：可能不通，它还不知道 pc-a 在哪
docker exec pc-a ping -c 2 10.88.0.3          # pc-a 先发起
docker exec gw-b ping -c 2 10.88.0.4          # 现在通了
docker exec gw-b wg show wg1 endpoints        # gw-b 自动学到了 pc-a 的公网映射地址
```

**第三步：体会维护成本**。给网络加入第 5 个节点 pc-b：重新生成配置，并数一数这次有几台机器的配置需要更新。再想一个问题：pc-a 和 pc-b 都在 NAT 后面，它们之间能直接通吗？缺了什么？

**第四步（可选）**：部署开源的 Tailscale 控制服务器 Headscale，把几个容器加进去，对比和手工 mesh 的差别。

**完成标准**

- [ ] 4 个节点两两都能 ping 通（10.88.0.1–4）
- [ ] 解释为什么 gw-b 一开始找不到 pc-a，而 pc-a 发起一次通信后就可以了（提示：WireGuard 会把对端地址更新为最近一个验证通过的包的来源）
- [ ] 回答第三步的两个问题，并列出一个 Mesh VPN 控制服务器至少要做的 4 件事

### 自测题

1. 为什么 TCP 上的 VPN 在丢包时会特别慢？
2. 一个公司要把机房和两家云的网络连起来，你倾向用哪类 VPN？为什么？
3. Mesh VPN 的控制服务器宕机，已经连上的节点之间还能通信吗？

**参考答案**

1. 外层 TCP 为了可靠会重传和减速，里层 TCP 也在重传和减速，两层叠加使延迟和吞吐都恶化（常称 TCP meltdown）。
2. 多用 IPsec：云厂商的 VPN 网关和企业防火墙都原生支持，还可以配合 BGP 自动交换路由（第 20 讲）。
3. 通常可以。数据本来就不经过控制服务器，但新节点加入、密钥更新、权限变更会停摆。

---

[← 第 17 讲](lecture-17.md) · [第五部分：复杂网络场景](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l18/) · [第 19 讲 →](lecture-19.md)
