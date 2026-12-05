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
