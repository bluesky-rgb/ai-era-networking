# 第 17 讲：VPN（一）——WireGuard 站点互联与远程接入

**实践目标：用 WireGuard 把两个家庭网络连成一张网，让 pc-a 直接 ping 通 pc-b 的内网地址；在隧道两端抓包，确认公网上只有密文；再把 vps 当成出差的笔记本，用「分流」方式远程接入家里的网络。**

**核心问题：VPN 到底做了什么？** 三件事：把内网的包整个装进另一个包（隧道，和第 7 讲 VXLAN 一样）、把内容加密、用密钥确认对方身份。

### 核心概念

**WireGuard 的设计**：每台设备一对公私钥，公钥就是身份；数据走 UDP（默认 51820）；代码很少，没有算法协商，配置只有几行。

**最关键的一个概念：AllowedIPs（加密路由）**。它同时做两件事：

- 发包时：目的地属于哪个 peer 的 AllowedIPs，就用这个 peer 的公钥加密、发给它
- 收包时：解密后的源地址必须属于这个 peer 的 AllowedIPs，否则丢弃

**两种典型用法**：

| 场景 | 谁连谁 | AllowedIPs 写什么 |
| --- | --- | --- |
| 站点互联（site-to-site） | 两地路由器之间建隧道，两边电脑无需安装任何东西 | 对方的整个内网网段 |
| 远程接入（remote access） | 笔记本连公司或家里的 VPN 网关 | 分流：只写公司网段；全局：0.0.0.0/0 |

**MTU**：加密和封装要占约 60–80 字节，WireGuard 接口默认 MTU 1420。第 23 讲会看到，MTU 处理不当是 VPN 最常见的故障。

### 类比：保密专车

两地办公室之间开了一条保密专车线：文件装进上锁的箱子（加密），箱子外只写两地的收发室地址（隧道），道路上的人只看得到箱子。AllowedIPs 是收发室的分拣规则：哪些部门的文件装哪辆车。

### 和 AI 的关系

- 公司自建机房与云上 GPU 集群互联、多个地域的推理服务互联，常用 IPsec 或 WireGuard 隧道
- 跨公网的大模型权重和数据传输，加密通道是基本要求

### 动手实践

先确认实验底座已运行。如果 `ip link add wg0 type wireguard` 报 Unknown device type，说明宿主机内核没有 WireGuard 模块，可以换到较新的 Linux 虚拟机里做。

**第一步：站点互联**。存为 `wg-site.sh`，运行 `bash wg-site.sh`：

```bash
#!/bin/bash
# 用 WireGuard 把 lan-a（192.168.10.0/24）和 lan-b（192.168.20.0/24）连起来
set -e

# 1. 两端各生成一对密钥：私钥自己留着，公钥交给对方
docker exec gw-a sh -c "umask 077; wg genkey > /a.key; wg pubkey < /a.key > /a.pub"
docker exec gw-b sh -c "umask 077; wg genkey > /b.key; wg pubkey < /b.key > /b.pub"
A_PUB=$(docker exec gw-a cat /a.pub)
B_PUB=$(docker exec gw-b cat /b.pub)

# 2. gw-a：去 192.168.20.0/24 的包，用 gw-b 的公钥加密后发到 203.0.113.20:51820
docker exec gw-a ip link add wg0 type wireguard
docker exec gw-a wg set wg0 private-key /a.key listen-port 51820 \
  peer "$B_PUB" endpoint 203.0.113.20:51820 allowed-ips 10.99.0.2/32,192.168.20.0/24
docker exec gw-a ip addr add 10.99.0.1/24 dev wg0
docker exec gw-a ip link set wg0 up
docker exec gw-a ip route add 192.168.20.0/24 dev wg0

# 3. gw-b：对称配置
docker exec gw-b ip link add wg0 type wireguard
docker exec gw-b wg set wg0 private-key /b.key listen-port 51820 \
  peer "$A_PUB" endpoint 203.0.113.10:51820 allowed-ips 10.99.0.1/32,192.168.10.0/24
docker exec gw-b ip addr add 10.99.0.2/24 dev wg0
docker exec gw-b ip link set wg0 up
docker exec gw-b ip route add 192.168.10.0/24 dev wg0

echo "隧道已建好"
```

验证和抓包（两个 tcpdump 各开一个终端）：

```bash
docker exec pc-a ping -c 3 192.168.20.100                  # 内网地址直接互通
docker exec gw-a wg show                                    # 看握手时间和收发字节数
docker exec gw-b tcpdump -ni eth0 -c 4 udp port 51820       # 公网口：只有密文 UDP
docker exec gw-b tcpdump -ni wg0 -c 4                       # 隧道口：解密后的原始 ping
```

**第二步：远程接入（分流）**。把 vps 当成出差的笔记本，只让去家里（192.168.10.0/24）的流量走 VPN：

```bash
docker exec vps sh -c "umask 077; wg genkey > /v.key; wg pubkey < /v.key > /v.pub"
V_PUB=$(docker exec vps cat /v.pub)
A_PUB=$(docker exec gw-a cat /a.pub)

# gw-a 多加一个 peer：这台笔记本只代表 10.99.0.3 这一个地址
docker exec gw-a wg set wg0 peer "$V_PUB" allowed-ips 10.99.0.3/32

# 笔记本端
docker exec vps ip link add wg0 type wireguard
docker exec vps wg set wg0 private-key /v.key \
  peer "$A_PUB" endpoint 203.0.113.10:51820 allowed-ips 10.99.0.0/24,192.168.10.0/24 persistent-keepalive 25
docker exec vps ip addr add 10.99.0.3/24 dev wg0
docker exec vps ip link set wg0 up
docker exec vps ip route add 192.168.10.0/24 dev wg0

docker exec -d pc-a sh -c "mkdir -p /www && echo 'hello from pc-a' > /www/index.html && cd /www && python3 -m http.server 80"
docker exec vps curl -s http://192.168.10.100            # 通过 VPN 访问家里的网站
```

**第三步：感受 MTU**。`-M do` 表示不允许分片，`-s` 是数据大小（再加 28 字节头部才是包的总长）：

```bash
docker exec pc-a ping -c 1 -M do -s 1472 192.168.20.100   # 1500 字节，会报 Frag needed
docker exec pc-a ping -c 1 -M do -s 1392 192.168.20.100   # 1420 字节，可以通过
```

**完成标准**

- [ ] pc-a 与 pc-b 互相 ping 通，并解释为什么 pc-b 看到的来源是 192.168.10.100，而不是 gw-a 的公网地址
- [ ] 用两份抓包说明：公网上看得到什么、看不到什么
- [ ] vps 通过 VPN 拿到 hello from pc-a，且 `docker exec vps curl -s -o /dev/null -w "%{http_code}\n" http://203.0.113.10` 这类公网访问不走 VPN
- [ ] 用第三步的结果算出隧道开销是多少字节

### 自测题

1. 如果把 gw-a 上对 gw-b 的 AllowedIPs 里的 192.168.20.0/24 删掉，会发生什么？
2. 远程接入时，为什么笔记本一端要加 persistent-keepalive？
3. 全局模式（AllowedIPs = 0.0.0.0/0）时，发往 VPN 服务器本身的加密包也会被路由进隧道，形成死循环，怎么解决？

**参考答案**

1. gw-a 不再知道该把去 lan-b 的包交给哪个 peer，会报「没有可达的路由」；gw-b 发来的、源地址是 192.168.20.x 的包也会被丢弃。
2. 笔记本往往在 NAT 后面，要定期发包保持 NAT 映射，网关才能随时把包送回来（第 16 讲）。
3. 给 VPN 服务器地址单独加一条走原网关的路由，或者用策略路由让带特定标记的加密包查另一张路由表。wg-quick 用的是后一种，第 19 讲会亲手做。

---

[← 第 16 讲](lecture-16.md) · [第五部分：复杂网络场景](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l17/) · [第 18 讲 →](lecture-18.md)
