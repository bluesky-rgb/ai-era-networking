#!/usr/bin/env bash
# 第 40 讲：SSH——加密登录、端口转发与跳板
# 本讲「动手实践」的全部命令汇总，原文和预期结果见 docs/part08-protocols-deep-dive/lecture-40.md
# 请按步骤逐段复制执行、对照输出，不要整个文件一次性运行：
# 有的命令需要两个终端、交互式进入容器，或需要先替换 <尖括号> 里的占位符。
exit 0  # 防止误整体运行

# ==== 第一步：在 vps 上装好 SSH 服务器，记下主机密钥指纹 ====
docker exec vps sh -c '
  apk add --no-cache openssh-server >/dev/null
  ssh-keygen -A                                   # 生成主机密钥
  echo "GatewayPorts yes" >> /etc/ssh/sshd_config # 允许 -R 转发的端口对外监听（第四步要用）
  /usr/sbin/sshd
  ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub'

# ==== 第二步：在 pc-a 上生成密钥，把公钥放到 vps ====
docker exec pc-a sh -c 'apk add --no-cache openssh-client >/dev/null && ssh-keygen -t ed25519 -N "" -f /root/.ssh/id_ed25519'
docker exec pc-a cat /root/.ssh/id_ed25519.pub | \
  docker exec -i vps sh -c 'mkdir -p /root/.ssh && cat >> /root/.ssh/authorized_keys && chmod 700 /root/.ssh && chmod 600 /root/.ssh/authorized_keys'

# ==== 第三步：用 -v 看三层流程 ====
docker exec -it pc-a ssh -v root@203.0.113.100 hostname 2>&1 | grep -E "Remote protocol|kex: algorithm|host key|Server host key|Authenticat|Offering|Accepted|channel"

# ==== 第四步：四种转发 ====
# 准备：vps 上起一个只听 127.0.0.1 的网站（从外面直接访问不到）
docker exec -d vps sh -c 'mkdir -p /srv && echo "vps 内部网站" > /srv/index.html && cd /srv && python3 -m http.server 8000 --bind 127.0.0.1'
docker exec pc-a curl -s -m 3 http://203.0.113.100:8000 || echo "直接访问失败（符合预期）"

# ① -L：把 vps 本机的 8000 拉到 pc-a 的 9000
docker exec -d pc-a ssh -N -o StrictHostKeyChecking=accept-new -L 9000:127.0.0.1:8000 root@203.0.113.100
sleep 1; docker exec pc-a curl -s http://127.0.0.1:9000          # 应看到「vps 内部网站」

# ② -D：把 pc-a 变成 SOCKS 代理，目标地址在 vps 那一侧解释
docker exec -d pc-a ssh -N -D 1080 root@203.0.113.100
sleep 1; docker exec pc-a curl -s --socks5 127.0.0.1:1080 http://127.0.0.1:8000   # 这里的 127.0.0.1 指的是 vps 自己

# ③ -R：内网穿透。pc-a 在 NAT 后面起一个网站，把它挂到 vps 的 8080 上
docker exec -d pc-a sh -c 'mkdir -p /www && echo "来自 NAT 后面的 pc-a" > /www/index.html && cd /www && python3 -m http.server 8081'
docker exec -d pc-a ssh -N -R 0.0.0.0:8080:127.0.0.1:8081 root@203.0.113.100
sleep 1; docker exec pc-b curl -s http://203.0.113.100:8080      # pc-b 从另一个 NAT 后面访问到了 pc-a 的网站
ssh -J root@203.0.113.100 -p 2222 root@127.0.0.1 hostname      # 应输出 pc-b
