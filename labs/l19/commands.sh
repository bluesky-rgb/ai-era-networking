#!/usr/bin/env bash
# 第 19 讲：策略路由与双线分流
# 本讲「动手实践」的全部命令汇总，原文和预期结果见 docs/part05-complex-scenarios/lecture-19.md
# 请按步骤逐段复制执行、对照输出，不要整个文件一次性运行：
# 有的命令需要两个终端、交互式进入容器，或需要先替换 <尖括号> 里的占位符。
exit 0  # 防止误整体运行

# ==== 第一步：加一条备用宽带 ====
docker network create --subnet 198.51.100.0/24 isp2
docker network connect --ip 198.51.100.10 isp2 gw-a      # gw-a 的 eth2：第二条宽带
docker network connect --ip 198.51.100.100 isp2 vps      # vps 的 eth1
docker exec gw-a iptables -t nat -A POSTROUTING -o eth2 -j MASQUERADE

docker exec vps ip addr add 100.100.100.100/32 dev lo
# 主路由表：去这个网站走 ISP1；100 号表：走 ISP2
docker exec gw-a ip route add 100.100.100.100/32 via 203.0.113.100
docker exec gw-a ip route add 100.100.100.100/32 via 198.51.100.100 table 100

# 终端 A：网站会打印访问者地址，用它判断流量走了哪条线
docker exec -it vps python3 -m http.server 80 --bind 100.100.100.100
# 终端 B
docker exec pc-a curl -s -o /dev/null http://100.100.100.100   # 访问者应为 203.0.113.10（ISP1）

# ==== 第二步：按源地址分流 ====
docker exec pc-a ip addr add 192.168.10.101/24 dev eth0
docker exec gw-a ip rule add from 192.168.10.101 table 100
docker exec pc-a curl -s -o /dev/null --interface 192.168.10.101 http://100.100.100.100   # 访问者应为 198.51.100.10
docker exec gw-a ip rule show

# ==== 第三步：按端口分流 ====
docker exec -it vps python3 -m http.server 8080 --bind 100.100.100.100   # 终端 C
docker exec gw-a iptables -t mangle -A PREROUTING -i eth1 -p tcp --dport 8080 -j MARK --set-mark 1
docker exec gw-a ip rule add fwmark 1 table 100
docker exec pc-a curl -s -o /dev/null http://100.100.100.100:8080      # 看终端 C 的访问者
docker exec pc-a curl -s -o /dev/null http://100.100.100.100           # 看终端 A 的访问者

# ==== 第四步：自动主备切换 ====
docker exec -d gw-a sh -c 'while true; do
  if ping -c 1 -W 1 -I eth0 203.0.113.100 >/dev/null 2>&1; then
    ip route replace 100.100.100.100/32 via 203.0.113.100
  else
    ip route replace 100.100.100.100/32 via 198.51.100.100
  fi
  sleep 2
done'

docker exec vps ip link set eth0 down        # 模拟 ISP1 上游故障（gw-a 自己的网卡还是好的）
sleep 4
docker exec gw-a ip route get 100.100.100.100
docker exec pc-a curl -s -o /dev/null -w "%{http_code}\n" http://100.100.100.100   # 仍然能访问
docker exec vps ip link set eth0 up          # 恢复，几秒后路由切回 ISP1
