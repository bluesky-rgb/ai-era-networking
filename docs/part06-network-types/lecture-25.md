# 第 25 讲：IPv6 实战

**实践目标：搭一个 IPv6 网络，让两台机器用 IPv6 互通并访问网站；抓到取代 ARP 的邻居发现（NDP）报文；并能手算 IPv6 地址压缩、子网划分和链路本地地址。**

**核心问题：IPv4 地址不够用靠 NAT 硬撑，IPv6 怎么从根上解决，又带来了哪些不同？** 地址从 32 位变成 128 位，每个设备都能有全球唯一的地址，不再需要 NAT；但地址分配、邻居发现、安全边界的做法都变了。

### 核心概念

**地址写法**：8 组 16 进制，每组前导 0 可省，连续的全 0 组可以用一次 `::` 代替。如 2001:0db8:0000:0000:0000:ff00:0042:8329 写成 2001:db8::ff00:42:8329。

**常见地址类型**：

| 前缀 | 类型 | 用途 |
| --- | --- | --- |
| 2000::/3 | 全球单播 | 互联网上可路由的地址 |
| fe80::/10 | 链路本地 | 每块网卡自动生成，只在本链路有效，NDP 和路由协议都靠它 |
| fc00::/7 | 唯一本地（ULA） | 相当于 IPv4 的私有地址 |
| ff00::/8 | 组播 | IPv6 没有广播，全靠组播；ff02::1 是「本链路所有节点」 |
| ::1 | 环回 | 相当于 127.0.0.1 |

**和 IPv4 的关键不同**：

- **邻居发现（NDP）**取代 ARP，用 ICMPv6 报文完成，所以**绝不能像 IPv4 那样随便屏蔽 ICMP**
- **地址自动配置（SLAAC）**：路由器广播网段前缀，主机自己生成后 64 位，不一定需要 DHCP；所以一个局域网标准就是 /64
- **不再需要 NAT**：每台设备都有公网地址，安全要靠防火墙而不是靠 NAT「顺便」挡住
- **过渡技术**：双栈（同时跑 v4 和 v6，最常见）、NAT64/DNS64（只有 v6 的网络访问 v4 网站）；客户端同时试 v4 和 v6、谁快用谁，叫 Happy Eyeballs

### 类比：门牌号改革

IPv4 像一个小区只有一个门牌号，全靠门卫（NAT）转信。IPv6 给每户人家都发了独立门牌，快递可以直接送到家门口；但小区还是需要门禁（防火墙）决定谁能进。

### 和 AI 的关系

- 超大规模集群和容器平台动辄需要数十万个地址，一些大型数据中心已在内部使用 IPv6
- 手机网络中 IPv6 很普遍，端侧 AI 应用要确保在纯 IPv6 和双栈环境都能正常联网

### 动手实践

**第一步：手算**。先自己算，再用 Python 核对：

```bash
python3 -c "
import ipaddress as ip
a = ip.ip_address('2001:0db8:0000:0000:0000:ff00:0042:8329')
print('压缩写法：', a.compressed)
n = ip.ip_network('2001:db8:abcd::/48')
print('一个 /48 能分出多少个 /64：', 2 ** (64 - 48))
print('前两个 /64：', list(n.subnets(new_prefix=64))[:2])
"
```

我跑的结果：压缩写法 2001:db8::ff00:42:8329；一个 /48 能分 65536 个 /64。通常一个企业或一个家庭宽带就能拿到 /48 或 /56。

**第二步：搭 IPv6 网络**（需要 netlab 镜像）：

```bash
docker network create --ipv6 --subnet fd00:25::/64 --subnet 172.31.25.0/24 v6net
docker run -d --name v6a --hostname v6a --cap-add NET_ADMIN --network v6net netlab sleep infinity
docker run -d --name v6b --hostname v6b --cap-add NET_ADMIN --network v6net netlab sleep infinity

docker exec v6a ip -6 addr show eth0       # 一个 fd00:25::x（ULA）+ 一个 fe80::（链路本地）
docker exec v6b ip -6 addr show eth0       # 记下 v6b 的 fd00:25:: 地址，下面用 <v6b地址> 代替
```

**第三步：抓邻居发现**。NDP 的「邻居请求 / 邻居通告」就是 IPv6 版的 ARP 询问和应答：

```bash
# 终端 A
docker exec v6b tcpdump -ni eth0 -c 6 icmp6
# 终端 B
docker exec v6a ip -6 neigh flush dev eth0
docker exec v6a ping -6 -c 2 <v6b地址>
docker exec v6a ip -6 neigh                 # 取代 ARP 表的邻居表
docker exec v6a ping -6 -c 2 ff02::1%eth0   # 发给「本链路所有节点」的组播，看谁回应
```

**第四步：用 IPv6 访问网站**。IPv6 地址写进 URL 时要加方括号：

```bash
docker exec -d v6b python3 -m http.server 8000 --bind ::
docker exec v6a curl -s -o /dev/null -w "%{http_code}\n" "http://[<v6b地址>]:8000/"
docker rm -f v6a v6b && docker network rm v6net     # 做完清理
```

**完成标准**

- [ ] 手算结果与 Python 一致
- [ ] 在抓包里找到 neighbor solicitation 和 neighbor advertisement，并说出前者发往的目的地址是一个组播地址（ff02::1:ff 开头）
- [ ] 用 IPv6 拿到 HTTP 200
- [ ] 解释：如果在 IPv6 网络的防火墙上把 ICMPv6 全部屏蔽，会发生什么

### 自测题

1. 把 fe80:0000:0000:0000:0042:acff:fe11:0002 压缩成最短写法。
2. 为什么 IPv6 的局域网前缀几乎总是 /64？
3. 有了 IPv6 以后，第 15–16 讲的内网穿透还需要吗？

**参考答案**

1. fe80::42:acff:fe11:2。
2. SLAAC 让主机自己生成后 64 位地址，前缀长度必须是 64。
3. 地址不再是障碍，但家用路由器和运营商的防火墙默认仍拦住入站连接，而且对方可能只有 IPv4；所以打洞和中继在实践中仍然需要，只是成功率更高。

---

[← 第 24 讲](lecture-24.md) · [第六部分：网络类型全景](README.md) · [返回目录](../../README.md) · [第 26 讲 →](lecture-26.md)
