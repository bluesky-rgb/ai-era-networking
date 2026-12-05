#!/bin/bash
# 第五部分实验底座：两个藏在 NAT 后面的家庭网络 + 一台公网服务器
#
#   pc-a 192.168.10.100 ── gw-a ──┐                 ┌── gw-b ── pc-b 192.168.20.100
#        (lan-a)     192.168.10.254│  wan 203.0.113.0/24  │192.168.20.254     (lan-b)
#                       203.0.113.10└───── vps ─────┘203.0.113.20
#                                     203.0.113.100
set -e

# 1. 构建一个装好常用网络工具的镜像（只需一次）
docker build -t netlab - <<'DOCKERFILE'
FROM alpine:3.20
RUN apk add --no-cache iproute2 iptables nftables conntrack-tools tcpdump \
    wireguard-tools python3 curl iperf3 bind-tools socat iputils
DOCKERFILE

# 2. 三个网络：公网 wan，两个内网（--internal 表示没有直接出口，只能经过家用路由器）
docker network create --subnet 203.0.113.0/24 wan
docker network create --internal --subnet 192.168.10.0/24 lan-a
docker network create --internal --subnet 192.168.20.0/24 lan-b

run() {
  name=$1; shift
  docker run -d --name "$name" --hostname "$name" --cap-add NET_ADMIN --dns 1.1.1.1 \
    --sysctl net.ipv4.conf.all.rp_filter=0 --sysctl net.ipv4.conf.default.rp_filter=0 \
    "$@" netlab sleep infinity
}

# 3. 公网服务器和两台家用路由器（eth0 = 公网口，eth1 = 内网口）
run vps  --network wan --ip 203.0.113.100
run gw-a --network wan --ip 203.0.113.10 --sysctl net.ipv4.ip_forward=1
run gw-b --network wan --ip 203.0.113.20 --sysctl net.ipv4.ip_forward=1
docker network connect --ip 192.168.10.254 lan-a gw-a
docker network connect --ip 192.168.20.254 lan-b gw-b

# 4. 两台内网电脑
run pc-a --network lan-a --ip 192.168.10.100
run pc-b --network lan-b --ip 192.168.20.100

# 5. 家用路由器的核心：出去的流量做源地址转换（NAT）
docker exec gw-a iptables -t nat -A POSTROUTING -o eth0 -j MASQUERADE
docker exec gw-b iptables -t nat -A POSTROUTING -o eth0 -j MASQUERADE

# 6. 内网电脑的默认网关指向家用路由器
docker exec pc-a ip route replace default via 192.168.10.254
docker exec pc-b ip route replace default via 192.168.20.254

echo "实验底座已就绪。检查路由器网卡：eth0 应为 203.0.113.x，eth1 应为 192.168.x.254"
docker exec gw-a ip -br addr
