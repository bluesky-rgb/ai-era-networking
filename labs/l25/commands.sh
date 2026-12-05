#!/usr/bin/env bash
# 第 25 讲：IPv6 实战
# 本讲「动手实践」的全部命令汇总，原文和预期结果见 docs/part06-network-types/lecture-25.md
# 请按步骤逐段复制执行、对照输出，不要整个文件一次性运行：
# 有的命令需要两个终端、交互式进入容器，或需要先替换 <尖括号> 里的占位符。
exit 0  # 防止误整体运行

# ==== 第一步：手算 ====
python3 -c "
import ipaddress as ip
a = ip.ip_address('2001:0db8:0000:0000:0000:ff00:0042:8329')
print('压缩写法：', a.compressed)
n = ip.ip_network('2001:db8:abcd::/48')
print('一个 /48 能分出多少个 /64：', 2 ** (64 - 48))
print('前两个 /64：', list(n.subnets(new_prefix=64))[:2])
"

# ==== 第二步：搭 IPv6 网络 ====
docker network create --ipv6 --subnet fd00:25::/64 --subnet 172.31.25.0/24 v6net
docker run -d --name v6a --hostname v6a --cap-add NET_ADMIN --network v6net netlab sleep infinity
docker run -d --name v6b --hostname v6b --cap-add NET_ADMIN --network v6net netlab sleep infinity

docker exec v6a ip -6 addr show eth0       # 一个 fd00:25::x（ULA）+ 一个 fe80::（链路本地）
docker exec v6b ip -6 addr show eth0       # 记下 v6b 的 fd00:25:: 地址，下面用 <v6b地址> 代替

# ==== 第三步：抓邻居发现 ====
# 终端 A
docker exec v6b tcpdump -ni eth0 -c 6 icmp6
# 终端 B
docker exec v6a ip -6 neigh flush dev eth0
docker exec v6a ping -6 -c 2 <v6b地址>
docker exec v6a ip -6 neigh                 # 取代 ARP 表的邻居表
docker exec v6a ping -6 -c 2 ff02::1%eth0   # 发给「本链路所有节点」的组播，看谁回应

# ==== 第四步：用 IPv6 访问网站 ====
docker exec -d v6b python3 -m http.server 8000 --bind ::
docker exec v6a curl -s -o /dev/null -w "%{http_code}\n" "http://[<v6b地址>]:8000/"
docker rm -f v6a v6b && docker network rm v6net     # 做完清理
