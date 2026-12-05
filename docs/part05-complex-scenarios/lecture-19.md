# 第 19 讲：策略路由与双线分流

**实践目标：给 gw-a 接上第二条「宽带」，分别按「是谁发的」和「访问什么端口」把流量分到两条线上；再写一个健康检查脚本，主线断了自动切到备线。**

**核心问题：普通路由只看目的地址，如果想「财务部走专线、其他人走宽带」怎么办？** 用策略路由：先按规则决定查哪张路由表，再在那张表里按目的地选路。

### 核心概念

**Linux 的两级选路**：

1. **规则（ip rule）**：按优先级从小到大匹配，条件可以是源地址、入接口、标记（fwmark）等，匹配后指定一张路由表
2. **路由表（ip route ... table N）**：在选中的表里按最长前缀匹配目的地（第 2 讲）

**fwmark（防火墙标记）**：用 iptables 按任意条件（端口、协议……）给包打一个数字标记，再用规则按标记选路由表。这是「按应用分流」的基础。

**常见场景**：

| 场景 | 做法 |
| --- | --- |
| 双宽带、按用户分流 | 按源地址选表 |
| 视频走便宜线、办公走专线 | 按端口或目的地打标记，按标记选表 |
| VPN 全局模式防环 | VPN 自己的加密包打标记，走原路由表；其他流量走隧道（wg-quick 的做法） |
| 主备切换 | 健康检查发现主线不通时，改写路由 |

**一个容易踩的坑**：切换线路后，NAT 之后的源地址变了，已经建立的长连接会断；还有「反向路径过滤」（rp\_filter）会把从「不该来的接口」进来的回包丢掉。实验底座已关掉 rp\_filter，第 23 讲会见到它打开时的样子。

### 类比：快递分拣

普通路由只看收件地址。策略路由先看寄件人和包裹类型：VIP 客户的件走空运线路表，生鲜走冷链线路表，其余走普通线路表，再在各自的线路表里按地址送。

### 和 AI 的关系

- 训练集群的服务器常有多张网卡（管理网、存储网、计算网），哪类流量走哪张卡就是策略路由问题；配错了，存储流量可能跑到千兆管理网上
- 调用海外和国内模型 API 时，企业常按目的地分流到不同的出口

### 动手实践

**第一步：加一条备用宽带**。vps 同时连两个「运营商」，并用 100.100.100.100 模拟互联网上的一个网站：

```bash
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
```

**第二步：按源地址分流**。给 pc-a 加第二个地址，假装是「财务部的电脑」：

```bash
docker exec pc-a ip addr add 192.168.10.101/24 dev eth0
docker exec gw-a ip rule add from 192.168.10.101 table 100
docker exec pc-a curl -s -o /dev/null --interface 192.168.10.101 http://100.100.100.100   # 访问者应为 198.51.100.10
docker exec gw-a ip rule show
```

**第三步：按端口分流**。访问 8080 端口的流量一律走 ISP2：

```bash
docker exec -it vps python3 -m http.server 8080 --bind 100.100.100.100   # 终端 C
docker exec gw-a iptables -t mangle -A PREROUTING -i eth1 -p tcp --dport 8080 -j MARK --set-mark 1
docker exec gw-a ip rule add fwmark 1 table 100
docker exec pc-a curl -s -o /dev/null http://100.100.100.100:8080      # 看终端 C 的访问者
docker exec pc-a curl -s -o /dev/null http://100.100.100.100           # 看终端 A 的访问者
```

**第四步：自动主备切换**。在 gw-a 上跑一个健康检查循环，每 2 秒从 ISP1 ping 一次对端：

```bash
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
```

**完成标准**

- [ ] 三种情况（默认、按源地址、按端口）都用 vps 日志里的访问者地址证明走对了线路
- [ ] 解释：为什么 vps 上的网卡还是好的，gw-a 却必须靠健康检查才发现故障（提示：真实网络里，光猫在线不代表宽带通）
- [ ] 切换时用 `docker exec pc-a sh -c "while true; do curl -s -o /dev/null -w '%{http_code} ' -m 1 http://100.100.100.100; sleep 0.5; done"` 观察，说出切换用了多久

### 自测题

1. 第三步为什么要在 PREROUTING 里打标记，而不是等路由选完再打？
2. 实验底座如果没有关掉 rp\_filter，第二步会出什么问题？
3. 为什么 VPN 全局模式要用标记而不是简单地改默认路由？

**参考答案**

1. 策略路由在路由决策时查规则，标记必须在这之前打上，PREROUTING 正是转发包在路由决策前经过的位置。
2. 回包从 eth2（ISP2）进来，但主路由表去 100.100.100.100 走 eth0，严格模式的 rp\_filter 会认为是伪造包而丢弃。
3. 默认路由指向隧道后，VPN 自己发给服务器的加密包也会被送进隧道，形成死循环；给加密包打标记、让它查原来的路由表，就能把两类流量分开。

---

[← 第 18 讲](lecture-18.md) · [第五部分：复杂网络场景](README.md) · [返回目录](../../README.md) · [第 20 讲 →](lecture-20.md)
