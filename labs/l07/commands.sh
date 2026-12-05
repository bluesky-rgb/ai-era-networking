#!/usr/bin/env bash
# 第 7 讲：VXLAN、SDN 与云网络
# 本讲「动手实践」的全部命令汇总，原文和预期结果见 docs/part02-datacenter/lecture-07.md
# 请按步骤逐段复制执行、对照输出，不要整个文件一次性运行：
# 有的命令需要两个终端、交互式进入容器，或需要先替换 <尖括号> 里的占位符。
exit 0  # 防止误整体运行
# 搭 underlay：两台「主机」h1、h2
docker network create --subnet 172.30.0.0/24 underlay
docker run -d --name h1 --cap-add NET_ADMIN --network underlay --ip 172.30.0.11 alpine sleep 1d
docker run -d --name h2 --cap-add NET_ADMIN --network underlay --ip 172.30.0.12 alpine sleep 1d
docker exec h1 apk add -q iproute2 tcpdump
docker exec h2 apk add -q iproute2 tcpdump

# 在两端各建一个 VXLAN 接口（VNI = 100），配上虚拟网段 192.168.100.0/24 的地址
docker exec h1 ip link add vx0 type vxlan id 100 remote 172.30.0.12 dstport 4789 dev eth0
docker exec h1 ip addr add 192.168.100.1/24 dev vx0
docker exec h1 ip link set vx0 up
docker exec h2 ip link add vx0 type vxlan id 100 remote 172.30.0.11 dstport 4789 dev eth0
docker exec h2 ip addr add 192.168.100.2/24 dev vx0
docker exec h2 ip link set vx0 up

# 终端 A：在 h2 的物理接口上抓 VXLAN 包
docker exec h2 tcpdump -ni eth0 -c 4 -e udp port 4789

# 终端 B：从 h1 用虚拟地址 ping h2
docker exec h1 ping -c 3 192.168.100.2

# 做完清理
docker rm -f h1 h2 && docker network rm underlay
