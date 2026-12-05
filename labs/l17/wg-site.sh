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
