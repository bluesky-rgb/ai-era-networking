#!/usr/bin/env bash
# 第 21 讲：防火墙与零信任
# 本讲「动手实践」的全部命令汇总，原文和预期结果见 docs/part05-complex-scenarios/lecture-21.md
# 请按步骤逐段复制执行、对照输出，不要整个文件一次性运行：
# 有的命令需要两个终端、交互式进入容器，或需要先替换 <尖括号> 里的占位符。
exit 0  # 防止误整体运行

# ==== 第一步：准备两个服务 ====
docker exec -d vps python3 -m http.server 80
docker exec -d vps python3 -m http.server 8000
docker exec pc-a curl -s -o /dev/null -w "%{http_code}\n" -m 3 http://203.0.113.100:80     # 200
docker exec pc-a curl -s -o /dev/null -w "%{http_code}\n" -m 3 http://203.0.113.100:8000   # 200，现在什么都能访问

# ==== 第二步：写防火墙 ====
docker exec -i gw-a nft -f - <<'EOF'
table inet lab {
  chain forward {
    type filter hook forward priority 0; policy drop;          # 1. 默认拒绝
    ct state established,related counter accept               # 2. 回包放行
    iifname "eth1" oifname "eth0" tcp dport { 80, 443 } counter accept   # 3. 内网只许上网页
    iifname "eth1" oifname "eth0" udp dport 53 counter accept           #    和查 DNS
    iifname "eth1" icmp type echo-request counter accept                #    和 ping
    counter drop                                               # 统计被拦下的包
  }
}
EOF

docker exec pc-a curl -s -o /dev/null -w "%{http_code}\n" -m 3 http://203.0.113.100:80     # 仍是 200
docker exec pc-a curl -s -o /dev/null -w "%{http_code}\n" -m 3 http://203.0.113.100:8000   # 超时
docker exec gw-a nft list ruleset                                                         # 看每条规则的计数

# ==== 第四步：按身份放行 ====
docker exec gw-a nft insert rule inet lab forward iifname "wg0" ip saddr 10.99.0.3 ip daddr 192.168.10.100 tcp dport 80 counter accept
docker exec vps curl -s -m 3 http://192.168.10.100        # 通：这是「持有 vps 密钥的人」
docker exec vps curl -s -m 3 http://192.168.10.100:22     # 不通：身份对了，但不是允许的服务
