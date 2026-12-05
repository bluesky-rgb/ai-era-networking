#!/usr/bin/env bash
# 第 2 讲：IP、路由与交换
# 本讲「动手实践」的全部命令汇总，原文和预期结果见 docs/part01-foundations/lecture-02.md
# 请按步骤逐段复制执行、对照输出，不要整个文件一次性运行：
# 有的命令需要两个终端、交互式进入容器，或需要先替换 <尖括号> 里的占位符。
exit 0  # 防止误整体运行

# ==== 主实验：自己当路由器 ====
docker network create --subnet 10.1.0.0/24 net1
docker network create --subnet 10.2.0.0/24 net2
docker run -d --name r --cap-add NET_ADMIN --sysctl net.ipv4.ip_forward=1 --network net1 --ip 10.1.0.254 alpine sleep 1d
docker network connect --ip 10.2.0.254 net2 r
docker run -d --name a --cap-add NET_ADMIN --network net1 --ip 10.1.0.10 alpine sleep 1d
docker run -d --name b --cap-add NET_ADMIN --network net2 --ip 10.2.0.10 alpine sleep 1d

# 第一次：还没配路由，应该不通
docker exec a ping -c 3 -W 1 10.2.0.10

# 告诉 a 和 b：去对面网段要经过 r
docker exec a ip route add 10.2.0.0/24 via 10.1.0.254
docker exec b ip route add 10.1.0.0/24 via 10.2.0.254

# 第二次：应该通了，并能看到经过 r
docker exec a ping -c 3 10.2.0.10
docker exec a traceroute 10.2.0.10
docker exec a ip neigh

# 做完清理
docker rm -f a b r && docker network rm net1 net2
