# 第 40 讲：SSH——加密登录、端口转发与跳板

**实践目标：在第五部分的实验底座上搭一台 SSH 服务器，用 `ssh -v` 看清密钥交换、主机密钥校验、公钥认证三个阶段；再分别用 `-L`、`-R`、`-D`、`-J` 做出本地转发、反向穿透、SOCKS 代理和跳板登录。**

**核心问题：SSH 不只是「远程登录」，它其实是一条加密隧道，里面可以同时跑终端、文件传输和任意 TCP 转发。它是怎么建立信任、又是怎么在一条连接里复用这么多东西的？**

### 使用场景

- **管理服务器和 GPU 节点**：登录、跑命令、用 scp / rsync 传模型和数据
- **访问只在服务器本机监听的服务**：远程的 Jupyter、TensorBoard、数据库管理界面，用 `-L` 拉到自己电脑上
- **内网穿透**：家里或公司内网的机器主动连一台公网服务器，用 `-R` 把自己的端口「挂」出去——和第 15 讲的 frp 是同一个思路
- **临时代理**：`-D` 把本机变成一个 SOCKS 代理，流量从服务器那一端出去
- **堡垒机 / 跳板机**：生产服务器不直接对外，先登跳板，再从跳板进去（`-J`），所有操作都留审计记录
- **Git**：`git@github.com:...` 走的就是 SSH

### 交互流程

一次 SSH 登录分三层，彼此叠在一起：

1. **传输层（建立加密通道）**
   - TCP 连上 22 端口后，双方先互发一行版本号（如 `SSH-2.0-OpenSSH_9.7`）
   - 互发自己支持的算法列表（密钥交换、主机密钥、加密、完整性校验），各选双方都支持的第一个
   - **密钥交换**（如 curve25519，新版本还会优先用抗量子的混合算法）：双方各自生成临时密钥，算出只有它们知道的共享密钥——和 TLS 1.3 的做法一样（第 35 讲）
   - **主机密钥校验**：服务器用自己的主机私钥对这次交换的结果签名。客户端去 `~/.ssh/known_hosts` 里查这把公钥：第一次见就问你「确定要信任吗」，之后若变了就报警
2. **认证层（证明你是谁）**：在已加密的通道里进行。公钥认证时，客户端用私钥对本次会话的唯一标识签名，服务器用 `authorized_keys` 里的公钥验证。私钥本身从不离开你的电脑，签名也无法被重放到另一次会话
3. **连接层（多路复用）**：一条 SSH 连接里可以开很多个**通道（channel）**：一个交互式终端、一个 sftp 会话、一个端口转发……各自有编号和流量窗口，互不干扰

端口转发就是在第 3 层做的：

| 参数 | 谁在监听 | 数据怎么走 | 一句话 |
| --- | --- | --- | --- |
| `-L 9000:目标:端口` | 本机 9000 | 本机 → 隧道 → 服务器去连目标 | 把远端的服务拉到本地 |
| `-R 8080:目标:端口` | 服务器 8080 | 服务器 → 隧道 → 本机去连目标 | 把本地的服务挂到远端（内网穿透） |
| `-D 1080` | 本机 1080（SOCKS） | 每个连接各自告诉代理要去哪，由服务器去连 | 一个临时的代理 |
| `-J 跳板` | — | 先连跳板，在跳板上开一个转发通道到目标的 22 端口，再在里面跑第二条 SSH | 端到端加密，跳板看不到你在目标上做了什么 |

### 关键机制

- **「主机密钥变了」警告不要直接删掉了事**：可能是重装了系统，也可能是中间人攻击。应该通过另一个渠道核对指纹。大规模场景用 **SSH 证书**：一个 CA 给所有主机和用户签发短期证书，就不用逐台分发公钥
- **为什么 SSH 里再跑 TCP 会变慢**：转发的数据先进 SSH 自己的通道窗口，再进外层 TCP。外层丢一个包，所有通道都卡住（第 36 讲的队头阻塞）；通道窗口小时，高延迟链路上跑不满带宽（BDP，第 34 讲）。长期、大流量的组网应该用 WireGuard 这类 UDP 隧道（第 17 讲）
- **保活**：`ServerAliveInterval 30` 让客户端定期发心跳，防止 NAT 和防火墙把空闲连接清掉（第 15 讲的 conntrack 超时）
- **连接复用**：`ControlMaster auto` + `ControlPersist 10m`，第二次 ssh 同一台机器直接复用已有连接开新通道，省掉握手，脚本里批量操作会快很多
- **加固三件事**：只用公钥认证（`PasswordAuthentication no`）、禁止 root 直接登录、只允许从跳板或 VPN 网段访问 22 端口。公网上的 22 端口每天都会被大量自动化暴力尝试

### 动手实践

使用第五部分的实验底座（`lab-up.sh`）：pc-a 在 NAT 后面，vps 在公网 203.0.113.100，pc-b 在另一个 NAT 后面。这一讲的命令需要 Docker，我只检查了语法，没有在本机实测。

**第一步：在 vps 上装好 SSH 服务器，记下主机密钥指纹**

```bash
docker exec vps sh -c '
  apk add --no-cache openssh-server >/dev/null
  ssh-keygen -A                                   # 生成主机密钥
  echo "GatewayPorts yes" >> /etc/ssh/sshd_config # 允许 -R 转发的端口对外监听（第四步要用）
  /usr/sbin/sshd
  ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub'
```

**第二步：在 pc-a 上生成密钥，把公钥放到 vps**

```bash
docker exec pc-a sh -c 'apk add --no-cache openssh-client >/dev/null && ssh-keygen -t ed25519 -N "" -f /root/.ssh/id_ed25519'
docker exec pc-a cat /root/.ssh/id_ed25519.pub | \
  docker exec -i vps sh -c 'mkdir -p /root/.ssh && cat >> /root/.ssh/authorized_keys && chmod 700 /root/.ssh && chmod 600 /root/.ssh/authorized_keys'
```

**第三步：用 -v 看三层流程**

```bash
docker exec -it pc-a ssh -v root@203.0.113.100 hostname 2>&1 | grep -E "Remote protocol|kex: algorithm|host key|Server host key|Authenticat|Offering|Accepted|channel"
```

对照输出找到：版本号交换、选中的密钥交换算法、服务器主机密钥指纹（和第一步对一下）、提供公钥、认证成功、打开通道。第一次连会问是否信任，输入 yes。同时在 gw-a 上抓包 `docker exec gw-a tcpdump -i eth0 -nn -A port 22 -c 6`：只有开头的版本号是明文，后面全是乱码。

**第四步：四种转发**

```bash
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
```

④ **-J 跳板 + 反向隧道：从 pc-a 登录藏在另一个 NAT 后面的 pc-b**（挑战）。思路：pc-b 装 sshd，并用 `ssh -N -R 2222:127.0.0.1:22 root@203.0.113.100` 把自己的 22 端口挂到 vps 的 2222（pc-b 也要先把公钥放进 vps）；再把 pc-a 的公钥放进 pc-b，然后在 pc-a 上：

```bash
ssh -J root@203.0.113.100 -p 2222 root@127.0.0.1 hostname      # 应输出 pc-b
```

这就是「不开任何入站端口、只靠一台公网机器」管理一群 NAT 后面的机器的做法。注意这里的 `127.0.0.1` 是从 vps 的视角去连的，而不是 pc-a 自己。

**完成标准**

- [ ] 在 -v 输出中指出了传输、认证、连接三层各自对应的行，并核对了主机密钥指纹
- [ ] -L、-D、-R 三种转发都拿到了预期内容
- [ ] （挑战）从 pc-a 登录到了 pc-b
- [ ] 在 vps 上删掉主机密钥重新生成、重启 sshd，在 pc-a 上看到「主机密钥变了」的警告并能解释它在防什么

### 自测题

1. 公钥认证时，如果有人抓到了你登录时的所有包，他能用这些包再登录一次吗？
2. 你要在笔记本上看远程 GPU 服务器上只监听 127.0.0.1:6006 的 TensorBoard，写出命令。
3. 为什么不建议用 SSH 的 -D 或 -L 做两个机房之间长期、大流量的互联？

**参考答案**

1. 不能。客户端签名的对象包含本次密钥交换产生的会话标识，每次登录都不同；而且整个认证过程都在加密通道里。
2. `ssh -N -L 6006:127.0.0.1:6006 user@gpu-server`，然后在笔记本浏览器打开 `http://127.0.0.1:6006`。
3. 所有流量挤在一条 TCP 里，丢包时队头阻塞、通道窗口限制吞吐；进程和连接断了要靠外部工具重连。WireGuard 这样在内核里封装 IP 包的 UDP 隧道更适合。

---

[← 第 39 讲](lecture-39.md) · [第八部分：协议原理深入](README.md) · [返回目录](../../README.md) · [第 41 讲 →](lecture-41.md)
