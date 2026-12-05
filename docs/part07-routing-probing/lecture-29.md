# 第 29 讲：路由进阶——选路规则、VRF、BGP 流量调度

**实践目标：在第 20 讲的 FRR 环境里，用静态路由、Local Preference 和 AS Path Prepend 三种办法，分别把去 h3 的流量「掰」到 r2 那条路上，并解释每种办法为什么生效；再在一台机器里建两个 VRF，让同一个网段在两张路由表里各走各的路。**

**核心问题：同一个目的地有好几条路由（来自静态配置、OSPF、BGP），路由器到底选哪条？怎么让它按我的意愿选？** 路由器按一个固定顺序比较，把这个顺序弄清楚，就知道该在哪一步下手。

### 核心概念

**选路的三层比较**：

1. **最长前缀优先**：/25 永远优先于 /24，不管来自什么协议（第 2、20 讲）
2. **前缀一样时，比管理距离**（越小越可信）：FRR 默认直连 0、静态 1、eBGP 20、OSPF 110、iBGP 200
3. **同一协议内，比协议自己的规则**：OSPF 比路径开销；BGP 按一长串属性依次比，前几项是：Weight（只在本机有效）→ **Local Preference**（越大越好，在本 AS 内传递）→ 本地发起 → **AS Path 长度**（越短越好）→ Origin → MED → ……
4. 都一样，就可以 ECMP 均分（第 6 讲）

**BGP 流量调度的两个方向**：

| 想控制 | 常用手段 | 原理 |
| --- | --- | --- |
| 自己出去走哪个口 | 对收到的路由设 Local Preference | 在第 3 步最先比较，压过 AS Path 长度 |
| 别人进来走哪个口 | 对发出的路由做 AS Path Prepend（重复加自己的 AS 号）、MED、更具体的前缀 | 让不想让对方走的那条路「看起来更远」 |

**VRF（虚拟路由转发）**：一台路由器里开出多张互相隔离的路由表，每个接口属于其中一张。不同 VRF 里可以有重叠的网段。用途：运营商的 MPLS VPN 给每个客户一个 VRF（第 27 讲）、把管理网和业务网彻底分开。和第 19 讲的策略路由相比，VRF 是按「接口归属」整体隔离，而不是按规则逐包挑选。

### 类比：选快递

先看地址写得最详细的那家（最长前缀）；地址一样详细，就看哪家最靠谱（管理距离）；同一家的不同线路，再看公司的内部偏好（Local Preference）和中转次数（AS Path）。VRF 就像一个前台同时替几家互不相干的公司收发快递，每家用自己的地址簿。

### 和 AI 的关系

- 大型集群用 BGP 管理上万条链路，维护时要把流量平滑地从某台交换机上「挤走」，靠的就是这些属性
- GPU 云平台用 VRF 把不同客户、管理网和存储网隔离

### 动手实践

**第零步：恢复干净的 BGP**。在第 20 讲做完的环境上，撤掉 r2 的劫持和 r1 的过滤：

```bash
docker exec r2 vtysh -c "conf t" -c "router bgp 65002" -c "address-family ipv4 unicast" \
  -c "no network 10.3.0.0/25" -c "no network 10.3.0.128/25"
docker exec r1 vtysh -c "conf t" -c "router bgp 65001" -c "address-family ipv4 unicast" \
  -c "no neighbor 10.0.12.12 prefix-list FROM-R2 in"
docker exec r1 vtysh -c "clear bgp ipv4 unicast * soft"
sleep 5
docker exec r1 vtysh -c "show bgp ipv4 unicast 10.3.0.0/24"   # 两条路径，最佳的是直连 r3
```

**第一步：静态路由压过 BGP（管理距离）**：

```bash
docker exec r1 vtysh -c "conf t" -c "ip route 10.3.0.0/24 10.0.12.12"
docker exec r1 vtysh -c "show ip route 10.3.0.0/24"     # 两条候选，带 > 的是被选中的
docker exec h1 traceroute -n 10.3.0.100
docker exec r1 vtysh -c "conf t" -c "no ip route 10.3.0.0/24 10.0.12.12"
```

**第二步：Local Preference（控制自己出去的路）**：

```bash
docker exec r1 vtysh -c "conf t" -c "route-map PREFER-R2 permit 10" -c "set local-preference 200" \
  -c "router bgp 65001" -c "address-family ipv4 unicast" -c "neighbor 10.0.12.12 route-map PREFER-R2 in"
docker exec r1 vtysh -c "clear bgp ipv4 unicast 10.0.12.12 soft in"
sleep 3
docker exec r1 vtysh -c "show bgp ipv4 unicast 10.3.0.0/24"   # 现在选了路径更长的 r2，注意 LocPrf 一列
docker exec r1 vtysh -c "conf t" -c "router bgp 65001" -c "address-family ipv4 unicast" \
  -c "no neighbor 10.0.12.12 route-map PREFER-R2 in"
docker exec r1 vtysh -c "clear bgp ipv4 unicast 10.0.12.12 soft in"
```

**第三步：AS Path Prepend（r3 控制别人怎么进来）**。r3 告诉 r1 时把自己的 AS 号多重复 3 次：

```bash
docker exec r3 vtysh -c "conf t" -c "route-map PREPEND permit 10" -c "set as-path prepend 65003 65003 65003" \
  -c "router bgp 65003" -c "address-family ipv4 unicast" -c "neighbor 10.0.13.11 route-map PREPEND out"
docker exec r3 vtysh -c "clear bgp ipv4 unicast 10.0.13.11 soft out"
sleep 3
docker exec r1 vtysh -c "show bgp ipv4 unicast 10.3.0.0/24"   # 直连那条的 AS Path 变长了
docker exec h1 traceroute -n 10.3.0.100
```

**第四步：VRF**。开一个独立容器，建 red 和 blue 两个 VRF，两边用同一个网段，却把 192.168.0.0/16 指向不同的下一跳（需要宿主机内核支持 VRF，大多数较新的 Linux 都支持）：

```bash
docker run -d --name vrfbox --cap-add NET_ADMIN netlab sleep infinity
docker exec vrfbox sh -c '
ip link add red type vrf table 10 && ip link set red up
ip link add blue type vrf table 20 && ip link set blue up
ip link add d-red type dummy && ip link set d-red master red && ip link set d-red up
ip link add d-blue type dummy && ip link set d-blue master blue && ip link set d-blue up
ip addr add 10.0.0.1/24 dev d-red
ip addr add 10.0.0.1/24 dev d-blue            # 同一个地址，在两个 VRF 里各不相干
ip route add 192.168.0.0/16 via 10.0.0.2 vrf red
ip route add 192.168.0.0/16 via 10.0.0.3 vrf blue
'
docker exec vrfbox ip route show vrf red
docker exec vrfbox ip route show vrf blue
docker exec vrfbox ip route get 192.168.1.1 vrf red     # 下一跳 10.0.0.2
docker exec vrfbox ip route get 192.168.1.1 vrf blue    # 下一跳 10.0.0.3
docker exec vrfbox ip route get 192.168.1.1             # 主路由表里根本没有这条
docker rm -f vrfbox
```

**完成标准**

- [ ] 三种办法都能让流量走 r2，并说出各自是在选路顺序的哪一步起作用
- [ ] 解释：为什么 Local Preference 能让 r1 选一条 AS Path 更长的路
- [ ] 说出：如果 r1 同时设了 Local Preference 偏向 r3，第三步的 Prepend 还管不管用
- [ ] VRF 实验里三次 `ip route get` 的结果各不相同

### 自测题

1. r1 从 OSPF 学到 10.3.0.0/24，又从 eBGP 学到 10.3.0.0/24，用哪条？如果 BGP 学到的是 10.3.0.0/25 呢？
2. 为什么 AS Path Prepend 只是「建议」，对方未必听？
3. VRF 和第 24 讲的 VLAN 都是「隔离」，区别是什么？

**参考答案**

1. 前缀一样时比管理距离，eBGP（20）优于 OSPF（110）；如果 BGP 的是 /25，去这 /25 范围内的地址由最长前缀决定，走 BGP。
2. 对方可以用自己的 Local Preference 覆盖；它在 AS Path 长度之前比较。
3. VLAN 隔离的是二层广播域，VRF 隔离的是三层路由表；实际网络里常一起使用，每个 VLAN 的网关接口归入对应的 VRF。

---

[← 第 28 讲](../part06-network-types/lecture-28.md) · [第七部分：路由进阶与网络探测](README.md) · [返回目录](../../README.md) · [第 30 讲 →](lecture-30.md)
