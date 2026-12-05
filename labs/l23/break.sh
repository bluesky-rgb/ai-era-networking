#!/bin/bash
# 第 23 讲：在实验底座上埋 5 个故障。先运行 lab-down.sh 和 lab-up.sh 得到一个干净的底座，再运行本脚本。
# 不要先看下面的内容！做完排障再回来对答案。
set -e

# 公网服务器上准备一个小文件和一个大文件
docker exec vps sh -c "mkdir -p /srv && echo ok > /srv/small.txt && dd if=/dev/urandom of=/srv/big.bin bs=1M count=2 2>/dev/null"
docker exec -d vps sh -c "cd /srv && python3 -m http.server 8000"

# ---- 以下是故障，请先自己排查 ----
docker exec pc-a sh -c "echo nameserver 192.168.10.53 > /etc/resolv.conf"
docker exec gw-a ip link set dev eth1 mtu 1300
docker exec gw-a iptables -A OUTPUT -p icmp --icmp-type fragmentation-needed -j DROP
docker exec pc-b ip route replace default via 192.168.20.253
docker exec gw-b iptables -t nat -D POSTROUTING -o eth0 -j MASQUERADE
docker exec gw-b iptables -A FORWARD -p tcp --dport 8000 -j DROP

echo "故障已埋好。用户报告的症状见第 23 讲。"
