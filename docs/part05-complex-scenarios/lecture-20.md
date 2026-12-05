# 第 20 讲：动态路由实战——OSPF 故障切换与 BGP 路由劫持

**实践目标：用开源路由软件 FRR 搭一个三角形网络；先跑 OSPF，拔掉一条链路，测出多少秒自动绕路；再改跑 BGP，亲手发动一次「路由劫持」把别人的流量引进黑洞，然后用过滤规则修好。**

**核心问题：路由表怎么自动维护？互联网为什么会出现「某大厂流量被引到别的国家」这种事故？** 路由器之间用协议互相告知「我能到哪里」；而 BGP 默认相信邻居说的话，有人说错（或故意说谎），流量就会被引走。

### 核心概念

|  | OSPF | BGP |
| --- | --- | --- |
| 用在哪 | 一个组织内部 | 不同组织（自治系统，AS）之间，也大量用在数据中心内部 |
| 怎么算路 | 每台路由器拿到全网拓扑，自己算最短路径 | 只看邻居告诉你的「网段 + 经过的 AS 列表」，按策略选 |
| 故障感知 | 靠 Hello 包，超时即判定邻居断开 | 靠会话保活，默认较慢，常配合 BFD |
| 防环 | 全网拓扑一致就不会成环 | 在 AS 列表里看到自己就丢弃 |

**路由劫持为什么能成功**：第 2 讲的最长前缀匹配。正主宣告 10.3.0.0/24，劫持者宣告两个更具体的 /25，所有路由器都会优先选 /25。防御手段：前缀过滤、RPKI（用密码学证明「哪个 AS 有权宣告哪个网段」）。

### 类比：问路

OSPF 像公司里人手一份完整地图，哪条路堵了立刻广播，各自重算。BGP 像不同城市的快递公司互相报价：「送到上海找我，要转两家」。如果一家公司谎称「上海浦东的件找我最快」，大家都会把浦东的件交给它。

### 和 AI 的关系

- 第 5 讲的大型训练集群普遍用 BGP 管理 Leaf 和 Spine 之间的路由，链路故障时自动绕开
- 对外提供推理 API 的公司，其 IP 地址一旦被劫持，用户请求可能被引到别处；RPKI 已是常规防护

### 动手实践

这一讲用独立的拓扑。存为 `frr-lab.sh`，运行 `bash frr-lab.sh`（需要先跑过第 15 讲的 `lab-up.sh` 构建 netlab 镜像）。FRR 官方镜像从 8.4.2 版开始放在 Quay.io，标签就是版本号；镜像需要通过挂载 daemons 文件来指定启动哪些协议。

```bash
#!/bin/bash
# 第 20 讲：三台 FRR 路由器组成三角形，两端各挂一台主机
#
#     h1 ── r1 ──────── r3 ── h3
#   10.1.0.100 \        / 10.3.0.100
#               ── r2 ──
#
# 链路：r1-r2 10.0.12.0/24，r1-r3 10.0.13.0/24，r2-r3 10.0.23.0/24
# 路由器 X 在每条链路上的地址末位都是 1X（r1=.11，r2=.12，r3=.13）
set -e
IMG=quay.io/frrouting/frr:10.0.0

# 1. 告诉 FRR 启动哪些路由协议
cat > daemons <<'DAEMONS'
zebra=yes
bgpd=yes
ospfd=yes
staticd=yes
vtysh_enable=yes
zebra_options="  -A 127.0.0.1 -s 90000000"
bgpd_options="   -A 127.0.0.1"
ospfd_options="  -A 127.0.0.1"
staticd_options="-A 127.0.0.1"
DAEMONS

# 2. 五个网络（全部 --internal，避免流量绕到宿主机）
for n in "net12 10.0.12.0/24" "net13 10.0.13.0/24" "net23 10.0.23.0/24" "lan1 10.1.0.0/24" "lan3 10.3.0.0/24"; do
  set -- $n; docker network create --internal --subnet "$2" "$1"
done

# 3. 三台路由器
router() {
  docker run -d --name "$1" --hostname "$1" --privileged --sysctl net.ipv4.ip_forward=1 \
    -v "$PWD/daemons:/etc/frr/daemons" --network "$2" --ip "$3" $IMG
}
router r1 net12 10.0.12.11
router r2 net12 10.0.12.12
router r3 net13 10.0.13.13
docker network connect --ip 10.0.13.11 net13 r1
docker network connect --ip 10.1.0.254 lan1 r1
docker network connect --ip 10.0.23.12 net23 r2
docker network connect --ip 10.0.23.13 net23 r3
docker network connect --ip 10.3.0.254 lan3 r3

# 4. 两台主机（用第 15 讲构建的 netlab 镜像）
host() {
  docker run -d --name "$1" --hostname "$1" --cap-add NET_ADMIN --network "$2" --ip "$3" netlab sleep infinity
  docker exec "$1" ip route replace default via "$4"
}
host h1 lan1 10.1.0.100 10.1.0.254
host h3 lan3 10.3.0.100 10.3.0.254
echo "拓扑已就绪"
```

**第一步：OSPF 和故障切换**。给三台路由器开 OSPF，并把 Hello 间隔调到 1 秒、超时 4 秒：

```bash
for r in r1 r2 r3; do
  docker exec $r vtysh -c "conf t" -c "router ospf" -c "network 10.0.0.0/8 area 0"
  for i in $(docker exec $r ls /sys/class/net | grep eth); do
    docker exec $r vtysh -c "conf t" -c "interface $i" -c "ip ospf hello-interval 1" -c "ip ospf dead-interval 4"
  done
done
sleep 10
docker exec r1 vtysh -c "show ip ospf neighbor"    # 应看到 2 个邻居
docker exec r1 vtysh -c "show ip route ospf"
docker exec h1 traceroute -n 10.3.0.100            # 应走 r1 → r3 直达

# 终端 B：持续 ping
docker exec h1 ping 10.3.0.100
# 终端 A：拔掉 r1-r3 的链路，观察终端 B 丢了几个包
docker network disconnect net13 r1
docker exec h1 traceroute -n 10.3.0.100            # 现在应绕道 r2
```

**第二步：换成 BGP**。三台路由器各算一个公司（AS 65001、65002、65003），r1 宣告 h1 所在网段，r3 宣告 h3 所在网段：

```bash
docker network connect --ip 10.0.13.11 net13 r1    # 先把链路接回来
for r in r1 r2 r3; do docker exec $r vtysh -c "conf t" -c "no router ospf"; done

docker exec r1 vtysh -c "conf t" -c "router bgp 65001" -c "no bgp ebgp-requires-policy" \
  -c "neighbor 10.0.12.12 remote-as 65002" -c "neighbor 10.0.13.13 remote-as 65003" \
  -c "address-family ipv4 unicast" -c "network 10.1.0.0/24"
docker exec r2 vtysh -c "conf t" -c "router bgp 65002" -c "no bgp ebgp-requires-policy" \
  -c "neighbor 10.0.12.11 remote-as 65001" -c "neighbor 10.0.23.13 remote-as 65003"
docker exec r3 vtysh -c "conf t" -c "router bgp 65003" -c "no bgp ebgp-requires-policy" \
  -c "neighbor 10.0.13.11 remote-as 65001" -c "neighbor 10.0.23.12 remote-as 65002" \
  -c "address-family ipv4 unicast" -c "network 10.3.0.0/24"
sleep 10
docker exec r1 vtysh -c "show bgp ipv4 unicast"   # 10.3.0.0/24 有两条路径，注意 AS Path 一列
docker exec h1 ping -c 2 10.3.0.100
```

**第三步：发动路由劫持**。r2 宣告两个更具体的 /25，并把它们指向黑洞：

```bash
docker exec r2 vtysh -c "conf t" -c "ip route 10.3.0.0/25 Null0" -c "ip route 10.3.0.128/25 Null0" \
  -c "router bgp 65002" -c "address-family ipv4 unicast" -c "network 10.3.0.0/25" -c "network 10.3.0.128/25"
sleep 5
docker exec r1 vtysh -c "show ip route 10.3.0.100"   # 现在指向谁？
docker exec r3 vtysh -c "show ip route 10.3.0.100"   # 连正主 r3 自己都中招了吗？
docker exec h1 ping -c 2 -W 1 10.3.0.100
```

**第四步：用前缀过滤修复**。r1 和 r3 都拒绝从 r2 接收 10.3.0.0/16 范围内的任何宣告：

```bash
for pair in "r1 65001 10.0.12.12" "r3 65003 10.0.23.12"; do
  set -- $pair
  docker exec $1 vtysh -c "conf t" \
    -c "ip prefix-list FROM-R2 seq 5 deny 10.3.0.0/16 le 32" \
    -c "ip prefix-list FROM-R2 seq 10 permit 0.0.0.0/0 le 32" \
    -c "router bgp $2" -c "address-family ipv4 unicast" -c "neighbor $3 prefix-list FROM-R2 in"
  docker exec $1 vtysh -c "clear bgp ipv4 unicast $3 soft in"
done
sleep 5
docker exec h1 ping -c 2 10.3.0.100
```

做完用 `frr-down.sh`（在本讲的 labs 目录里）清理。

**完成标准**

- [ ] 第一步测出 OSPF 绕路用了多久，并和「超时 4 秒」对应起来
- [ ] 第二步说出 r1 去 10.3.0.0/24 为什么选直连 r3 而不是经过 r2（看 AS Path 长度）
- [ ] 第三步解释：为什么连 r3 自己去自己的网段也被引到了 r2
- [ ] 第四步修复后 h1 重新 ping 通 h3，并说明为什么只在 r1 上过滤不够

### 自测题

1. 把 OSPF 的 Hello 间隔调得很小，有什么代价？
2. 如果 r2 只宣告和正主一样的 10.3.0.0/24，劫持还能成功吗？
3. RPKI 比手工写前缀过滤好在哪里？

**参考答案**

1. 协议流量和 CPU 开销增加，网络稍有抖动就可能误判邻居掉线；生产环境更常用专门的快速检测协议 BFD。
2. 只能部分成功：每台路由器会在两条同样长度的前缀里按 AS Path 等属性选一条，离 r2 近的会被引走。
3. 不用每家自己维护清单；网段持有人用证书签发「哪个 AS 可以宣告、最长到 /几」，所有路由器都能自动校验。

来源：[FRR 发布说明（镜像仓库）](https://www.frrouting.org/release)、[FRR 邮件列表：镜像需挂载 daemons 文件](https://lists.frrouting.org/archives/list/frog@lists.frrouting.org/thread/BQYHXUAXXAJIUVBVIJLIO2TQKZEKOKAW/)

---

[← 第 19 讲](lecture-19.md) · [第五部分：复杂网络场景](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l20/) · [第 21 讲 →](lecture-21.md)
