# 第 21 讲：防火墙与零信任

**实践目标：把 gw-a 变成一台「默认拒绝」的状态防火墙，只放行你允许的流量，用计数器证明它在工作；再结合第 17 讲的 VPN，实现「按身份而不是按位置」的放行。**

**核心问题：为什么只写了「允许内网访问外网」，回包却能进来？又为什么说「在内网就可信」已经过时了？** 前一个靠连接跟踪（第 15 讲的 conntrack）；后一个是因为 VPN、穿透、云服务已经让「内外」的界线不再清楚。

### 核心概念

**状态防火墙的三条基本规则**：

1. 默认策略是拒绝（policy drop）
2. 属于已建立连接的包一律放行（ct state established,related）
3. 只为「新连接」逐条写允许规则：从哪里来、到哪里去、什么协议和端口

**规则的三个位置**：input（发给路由器自己的）、forward（经过路由器转发的）、output（路由器自己发出的）。家用路由器和企业边界防火墙主要管 forward。

**零信任**：不因为「你在内网」就信任你。每次访问都按**身份**（谁、用什么设备）和**最小权限**（只能访问需要的那个服务）单独判断。常见实现：用 VPN 密钥或证书代表身份，服务之间用双向 TLS（mTLS），接入网关按用户和设备做授权。

### 类比：小区门禁 vs 办公楼刷卡

传统防火墙像小区大门：进了门就哪都能去。零信任像办公楼里每一扇门都要刷卡，而且卡只开你该去的那几扇门。

### 和 AI 的关系

- GPU 集群、模型权重、训练数据都是高价值目标，管理网、存储网、推理入口之间常用防火墙严格隔离
- Agent 能调用的工具服务（第 14 讲）也应按零信任处理：每个调用都验证身份、只给最小权限

### 动手实践

**第一步：准备两个服务**。vps 上 80 端口当「网站」，8000 端口当「不该访问的服务」：

```bash
docker exec -d vps python3 -m http.server 80
docker exec -d vps python3 -m http.server 8000
docker exec pc-a curl -s -o /dev/null -w "%{http_code}\n" -m 3 http://203.0.113.100:80     # 200
docker exec pc-a curl -s -o /dev/null -w "%{http_code}\n" -m 3 http://203.0.113.100:8000   # 200，现在什么都能访问
```

**第二步：写防火墙**。用 nftables（Linux 现在推荐的防火墙框架）：

```bash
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
```

**第三步：给端口映射开门**。重新加上第 15 讲的 DNAT（pc-a 的 80 端口网站要在运行），你会发现外面仍然进不来。自己写一条规则放行它（提示：`ct status dnat`），并只允许 vps 一个来源。注意用 \`nft insert rule\`：insert 把规则插到最前面，而 add 会把它排在最后那条 drop 后面，永远轮不到。

**第四步：按身份放行**。先做好第 17 讲的远程接入（vps 的 VPN 地址是 10.99.0.3）。在 forward 链里加一条：只有从 wg0 进来、源地址是 10.99.0.3 的流量，才能访问 pc-a 的 80 端口：

```bash
docker exec gw-a nft insert rule inet lab forward iifname "wg0" ip saddr 10.99.0.3 ip daddr 192.168.10.100 tcp dport 80 counter accept
docker exec vps curl -s -m 3 http://192.168.10.100        # 通：这是「持有 vps 密钥的人」
docker exec vps curl -s -m 3 http://192.168.10.100:22     # 不通：身份对了，但不是允许的服务
```

由于 WireGuard 的 AllowedIPs 保证了 10.99.0.3 只可能来自持有对应私钥的设备，这条规则实际上就是「按设备身份授权」。

做完删除防火墙：`docker exec gw-a nft delete table inet lab`。

**完成标准**

- [ ] 用 `nft list ruleset` 的计数说明：8000 端口的包落在了哪条规则上
- [ ] 解释拿掉「ct state established,related」那一行后，为什么连 80 端口也打不开了
- [ ] 第三步写出只放行 vps 的 DNAT 规则并验证
- [ ] 第四步说明：这和「只要连上 VPN 就能访问整个内网」有什么不同

### 自测题

1. 为什么防火墙规则通常把「放行已建立连接」放在最前面？
2. 内网一台电脑中了木马，它主动连向外面的 443 端口，第二步的防火墙能拦住吗？这说明了什么？
3. 第 15 讲的反向中继对公司防火墙意味着什么？

**参考答案**

1. 绝大多数包都属于已建立连接，放在前面能最快匹配；也确保后面再严的规则都不会误伤回包。
2. 拦不住，443 是被允许的。端口级防火墙只能管「能不能连」，管不了「连的是谁、做什么」，还需要域名过滤、终端防护等手段。
3. 内网机器主动向外建连，防火墙看到的是一条普通的出站连接也会放行，但实际上给外部开了一条进入内网的通道。这就是企业普遍限制私自使用穿透工具的原因。

---

[← 第 20 讲](lecture-20.md) · [第五部分：复杂网络场景](README.md) · [返回目录](../../README.md) · [第 22 讲 →](lecture-22.md)
