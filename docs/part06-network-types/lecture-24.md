# 第 24 讲：网络类型全景与局域网二层

**实践目标：先用一张总表把常见的网络类型归类，标出你自己每天在用哪些；再在一根「线」上划出两个 VLAN，验证它们互相隔离、只能经路由器互通，并抓到一次完整的 DHCP 过程。**

**核心问题：办公室里所有电脑插在同一台交换机上，为什么财务部和访客 Wi-Fi 互相看不到？** 因为交换机把它们划进了不同的 VLAN：物理上在一起，逻辑上是两张网。

### 网络类型全景

| 分类角度 | 类型 | 典型例子 | 本系列 |
| --- | --- | --- | --- |
| 按覆盖范围 | 个人网（PAN） | 蓝牙耳机、手表 | 第 26 讲 |
|  | 局域网（LAN） | 家庭、办公室 | 第 2、24 讲 |
|  | 园区网、城域网（CAN/MAN） | 大学校园、城市光纤环 | 第 27 讲 |
|  | 广域网（WAN）与互联网 | 企业跨地互联、运营商骨干 | 第 20、27 讲 |
| 按传输介质 | 有线 | 双绞线、光纤、同轴电缆 | 第 1、12 讲 |
|  | 无线 | Wi-Fi、4G/5G、卫星、蓝牙、LoRa | 第 26 讲 |
| 按用途 | 数据中心与 AI 后端网 | Spine-Leaf、InfiniBand、RoCE | 第 5–12 讲 |
|  | 存储网 | FC SAN、iSCSI、NVMe-oF | 第 28 讲 |
|  | 工业与车载网 | 工业以太网、TSN、CAN 总线 | 第 28 讲 |
|  | 内容分发网 | CDN、Anycast | 第 13、27 讲 |
| 按构建方式 | 物理网（underlay） | 真实的交换机、路由器、链路 | 第 2、5 讲 |
|  | 叠加网（overlay） | VLAN、VXLAN、VPN、SD-WAN、Mesh VPN | 第 7、17–18、24、27 讲 |
| 按通信方式 | 单播 / 广播 / 组播 / 任播 | 网页 / ARP、DHCP / 直播、行情 / DNS 根服务器 | 第 24、27、28 讲 |
| 按协议版本 | IPv4 / IPv6 | 大多数网络两者并存 | 第 25 讲 |

### 核心概念：局域网二层

**广播域**：一个广播包（比如 ARP、DHCP 请求）能到达的范围。机器越多，广播越多，安全边界也越模糊。

**VLAN**：在以太网帧里插一个 4 字节的 802.1Q 标签，写上 VLAN 号（1–4094）。交换机只在同一 VLAN 内转发，一台交换机就被切成多个广播域。

- **Access 口**：接电脑，只属于一个 VLAN，电脑完全不知道标签的存在
- **Trunk 口**：接交换机或路由器，一根线上跑多个 VLAN，靠标签区分
- **单臂路由**：路由器只用一根 Trunk 线，为每个 VLAN 建一个子接口当网关，负责 VLAN 之间的互通

**DHCP**：电脑开机时自动拿地址的协议，四步常简称 DORA：Discover（广播问「谁能给我地址」）→ Offer → Request → Ack。因为是广播，每个 VLAN 都要有自己的 DHCP 服务器或中继。

**STP（生成树协议）**：二层网络一旦接成环，广播会在环里无限循环（广播风暴），几秒内就能打满整张网。STP 自动堵掉多余的端口，把环变成树。这也是第 5 讲数据中心改用三层路由的原因之一。

### 类比：同一栋楼里的不同公司

一栋写字楼（交换机）里住着几家公司（VLAN），各自的广播只在自家楼层响。货梯（Trunk）里的箱子贴着公司名牌子（标签）。两家公司要互通，得经过一楼的收发室（路由器）。

### 和 AI 的关系

- GPU 服务器的管理口（BMC）、业务口、存储口常划分在不同 VLAN，防止互相干扰和越权访问
- 装机时成百上千台服务器同时从网络启动，靠的就是 DHCP 和 PXE

### 动手实践

**第一步：标出你自己的网络**。对照上面的总表，列出你今天用过的网络（至少 6 种，比如手机的 5G、家里的 Wi-Fi、公司 VPN、蓝牙耳机……），并写出每种属于哪几个分类。

**第二步：搭 VLAN 实验**。需要第 15 讲构建的 netlab 镜像。存为 `vlan-lab.sh`，运行 `bash vlan-lab.sh`：

```bash
#!/bin/bash
# 第 24 讲：一根「线」（Docker 网络 vlanlab）上跑两个 VLAN，加一台单臂路由器
#   rtr：VLAN 10 网关 10.10.0.1，VLAN 20 网关 10.20.0.1
#   h10：VLAN 10，10.10.0.10      h20：VLAN 20，10.20.0.20
#   h10b：先放进 VLAN 20 却配 VLAN 10 的地址，用来演示隔离；后面再用 DHCP 拿地址
set -e
docker network create vlanlab
docker run -d --name rtr --hostname rtr --cap-add NET_ADMIN --sysctl net.ipv4.ip_forward=1 --network vlanlab netlab sleep infinity
for n in h10 h20 h10b; do
  docker run -d --name $n --hostname $n --cap-add NET_ADMIN --network vlanlab netlab sleep infinity
done

# vlan 子接口：从 eth0 发出的帧都会带上 802.1Q 标签（VLAN 号）
vif() {  # 用法：vif 容器 VLAN号 地址/掩码（地址可为空）
  docker exec $1 ip link add link eth0 name eth0.$2 type vlan id $2
  [ -n "$3" ] && docker exec $1 ip addr add $3 dev eth0.$2
  docker exec $1 ip link set eth0.$2 up
}
vif rtr 10 10.10.0.1/24
vif rtr 20 10.20.0.1/24
vif h10 10 10.10.0.10/24
vif h20 20 10.20.0.20/24
docker exec h10 ip route add 10.20.0.0/24 via 10.10.0.1
docker exec h20 ip route add 10.10.0.0/24 via 10.20.0.1
vif h10b 20 10.10.0.11/24          # 地址属于 VLAN 10 的网段，人却在 VLAN 20
echo "VLAN 实验环境已就绪"
```

**第三步：验证隔离与互通**：

```bash
docker exec h10 ping -c 2 10.20.0.20             # 跨 VLAN：经 rtr 转发，能通
docker exec h10 traceroute -n 10.20.0.20          # 中间有一跳 10.10.0.1
docker exec h10b ping -c 2 -W 1 10.10.0.10        # 同网段、不同 VLAN：不通
docker exec rtr tcpdump -eni eth0 -c 4 icmp       # -e 显示二层头，可以看到 vlan 10 / vlan 20 标签
```

**第四步：DHCP**。把 h10b 放回 VLAN 10，让它自动拿地址：

```bash
docker exec rtr apk add -q dnsmasq
docker exec -d rtr dnsmasq --no-daemon --port=0 --interface=eth0.10 --bind-interfaces \
  --dhcp-range=10.10.0.100,10.10.0.150,1h --dhcp-option=3,10.10.0.1
docker exec h10b ip link del eth0.20
docker exec h10b ip link add link eth0 name eth0.10 type vlan id 10
docker exec h10b ip link set eth0.10 up

# 终端 A：抓 DHCP 的四个包
docker exec rtr tcpdump -ni eth0.10 -c 4 port 67 or port 68
# 终端 B：用 busybox 自带的 DHCP 客户端请求地址
docker exec h10b udhcpc -i eth0.10 -n -q
docker exec h10b ip -br addr show eth0.10        # 应拿到 10.10.0.1xx
docker exec h10b ping -c 2 10.10.0.10            # 现在能通了
```

做完清理：`docker rm -f rtr h10 h20 h10b && docker network rm vlanlab`。

**完成标准**

- [ ] 列出自己用过的至少 6 种网络并归类
- [ ] 用 tcpdump -e 的输出证明帧上确实带了 VLAN 标签
- [ ] 解释 h10b 一开始为什么 ping 不通同网段的 h10（提示：它的 ARP 广播发到了哪个 VLAN）
- [ ] 抓到 DHCP 的 Discover、Offer、Request、Ack 四个包

### 自测题

1. 两台交换机之间的连线要传 3 个 VLAN，这个口应该配成什么模式？
2. 为什么 DHCP 请求不能直接跨过路由器？企业网络怎么解决？
3. VLAN 号只有 4094 个，大型云平台怎么办？

**参考答案**

1. Trunk，并允许这 3 个 VLAN 通过。
2. DHCP Discover 是广播，路由器不转发广播；在路由器上配 DHCP 中继，把广播转成单播发给集中的 DHCP 服务器。
3. 用 VXLAN（24 位 VNI，约 1600 万个）在三层网络上叠加二层（第 7 讲）。

---

[← 第 23 讲](../part05-complex-scenarios/lecture-23.md) · [第六部分：网络类型全景](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l24/) · [第 25 讲 →](lecture-25.md)
