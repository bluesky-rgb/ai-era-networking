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
