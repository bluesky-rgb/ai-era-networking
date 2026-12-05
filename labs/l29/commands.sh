#!/usr/bin/env bash
# 第 29 讲：路由进阶——选路规则、VRF、BGP 流量调度
# 本讲「动手实践」的全部命令汇总，原文和预期结果见 docs/part07-routing-probing/lecture-29.md
# 请按步骤逐段复制执行、对照输出，不要整个文件一次性运行：
# 有的命令需要两个终端、交互式进入容器，或需要先替换 <尖括号> 里的占位符。
exit 0  # 防止误整体运行

# ==== 第零步：恢复干净的 BGP ====
docker exec r2 vtysh -c "conf t" -c "router bgp 65002" -c "address-family ipv4 unicast" \
  -c "no network 10.3.0.0/25" -c "no network 10.3.0.128/25"
docker exec r1 vtysh -c "conf t" -c "router bgp 65001" -c "address-family ipv4 unicast" \
  -c "no neighbor 10.0.12.12 prefix-list FROM-R2 in"
docker exec r1 vtysh -c "clear bgp ipv4 unicast * soft"
sleep 5
docker exec r1 vtysh -c "show bgp ipv4 unicast 10.3.0.0/24"   # 两条路径，最佳的是直连 r3

# ==== 第一步：静态路由压过 BGP（管理距离） ====
docker exec r1 vtysh -c "conf t" -c "ip route 10.3.0.0/24 10.0.12.12"
docker exec r1 vtysh -c "show ip route 10.3.0.0/24"     # 两条候选，带 > 的是被选中的
docker exec h1 traceroute -n 10.3.0.100
docker exec r1 vtysh -c "conf t" -c "no ip route 10.3.0.0/24 10.0.12.12"

# ==== 第二步：Local Preference（控制自己出去的路） ====
docker exec r1 vtysh -c "conf t" -c "route-map PREFER-R2 permit 10" -c "set local-preference 200" \
  -c "router bgp 65001" -c "address-family ipv4 unicast" -c "neighbor 10.0.12.12 route-map PREFER-R2 in"
docker exec r1 vtysh -c "clear bgp ipv4 unicast 10.0.12.12 soft in"
sleep 3
docker exec r1 vtysh -c "show bgp ipv4 unicast 10.3.0.0/24"   # 现在选了路径更长的 r2，注意 LocPrf 一列
docker exec r1 vtysh -c "conf t" -c "router bgp 65001" -c "address-family ipv4 unicast" \
  -c "no neighbor 10.0.12.12 route-map PREFER-R2 in"
docker exec r1 vtysh -c "clear bgp ipv4 unicast 10.0.12.12 soft in"

# ==== 第三步：AS Path Prepend（r3 控制别人怎么进来） ====
docker exec r3 vtysh -c "conf t" -c "route-map PREPEND permit 10" -c "set as-path prepend 65003 65003 65003" \
  -c "router bgp 65003" -c "address-family ipv4 unicast" -c "neighbor 10.0.13.11 route-map PREPEND out"
docker exec r3 vtysh -c "clear bgp ipv4 unicast 10.0.13.11 soft out"
sleep 3
docker exec r1 vtysh -c "show bgp ipv4 unicast 10.3.0.0/24"   # 直连那条的 AS Path 变长了
docker exec h1 traceroute -n 10.3.0.100

# ==== 第四步：VRF ====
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
