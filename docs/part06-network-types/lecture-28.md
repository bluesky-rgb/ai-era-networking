# 第 28 讲：组播与专用网络——存储、工业、车载

**实践目标：用两个 Python 脚本实现「发一次、多人收到」的组播，抓到接收方加入组时发出的 IGMP 报文，并验证组播默认过不了路由器；再认识存储、工业、车载这些「不走寻常路」的网络。**

**核心问题：证券交易所要把行情同时发给上千个客户，逐个发一遍太慢也太浪费，怎么办？** 用组播：发送方只发一份，网络在分叉处复制，只送到「加入了这个组」的接收者那里。

### 核心概念

**四种通信方式**：单播（一对一）、广播（一对本网段所有人）、组播（一对一组自愿加入的人）、任播（一对多个中最近的一个，第 27 讲）。

**组播怎么工作**：

- 组地址：224.0.0.0/4；239.0.0.0/8 是组织内部使用的范围
- 主机用 **IGMP** 告诉本网段「我要加入某组」，交换机可以用 IGMP 侦听只把数据送到有人要的端口
- 跨路由器要靠 **PIM** 等组播路由协议建一棵分发树；互联网上基本不支持组播，它主要用在企业和运营商内部

**专用网络**：

| 领域 | 网络 | 为什么不用普通以太网 / IP |
| --- | --- | --- |
| 存储 | FC SAN、iSCSI、NVMe-oF（可跑在 RDMA 上） | 磁盘读写要求不丢、低延迟；FC 生来就是无损的，NVMe-oF 把本地 SSD 的协议搬到网络上 |
| 工业 | Modbus、Profinet、EtherCAT、TSN（时间敏感网络） | 机器控制要求「保证在几微秒内到达」，而不只是「平均很快」 |
| 车载 | CAN / CAN FD、LIN、车载以太网 | 线束要轻、抗干扰、成本低；CAN 没有地址，按消息优先级仲裁 |
| 金融 | 组播行情、低延迟交换机、微波链路 | 比的是微秒，有人用微波只因为它在空气中比光纤里快 |
| 广电 | IPTV 组播 | 一个频道同时发给大量用户 |

### 类比：电台广播

单播像逐个打电话通知；广播像在楼里用大喇叭喊；组播像电台：电台只播一次，谁把收音机调到这个频道（加入组）谁就能听到。

### 和 AI 的关系

- 训练集群要从存储系统持续读入海量数据，并定期写出保存点（checkpoint），存储网络常用 RDMA 或 NVMe-oF，和第 9 讲是同一套技术
- 机器人、自动驾驶里的 AI 要通过车载网络和工业网络读传感器、发控制指令，延迟必须有保证
- 把同一份模型权重分发到上千台服务器，逐台传送很慢，类组播的思路（树形或点对点分发）是常见优化

### 动手实践

**第一步：两个脚本**。接收方存为 `mcast_recv.py`：

```python
# 组播接收方：加入组 239.1.1.1，收发给这个组的所有消息
# 用法：python3 mcast_recv.py [本机网卡 IP]
import socket, struct, sys

GROUP, PORT = "239.1.1.1", 5007
iface = sys.argv[1] if len(sys.argv) > 1 else "0.0.0.0"
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("", PORT))
# 加入组播组：内核会发 IGMP 报告，告诉交换机/路由器「这个口有人要这个组的数据」
s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, struct.pack("4s4s", socket.inet_aton(GROUP), socket.inet_aton(iface)))
print(f"已加入组 {GROUP}，等待消息")
while True:
    data, addr = s.recvfrom(1024)
    print(f"来自 {addr[0]}：{data.decode()}")
```

发送方存为 `mcast_send.py`：

```python
# 组播发送方：发一次，组里所有成员都能收到，发送方不用知道有多少接收者
# 用法：python3 mcast_send.py [本机网卡 IP] [TTL]
import socket, sys, time

GROUP, PORT = "239.1.1.1", 5007
iface = sys.argv[1] if len(sys.argv) > 1 else "0.0.0.0"
ttl = int(sys.argv[2]) if len(sys.argv) > 2 else 1     # TTL=1 表示只在本网段，不过路由器
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, ttl)
s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(iface))
for i in range(5):
    s.sendto(f"第 {i} 条行情".encode(), (GROUP, PORT))
    time.sleep(0.5)
print("发送完毕")
```

我在本机回环网卡上跑过：两个接收方各自收到了全部 5 条消息，而发送方只发了一遍。你也可以先在自己电脑上开两个终端运行 `python3 mcast_recv.py 127.0.0.1`，再在第三个终端运行 `python3 mcast_send.py 127.0.0.1`。

**第二步：在实验底座的 lan-a 里跑**。先在 lan-a 里加一台电脑 pc-a2：

```bash
docker run -d --name pc-a2 --hostname pc-a2 --cap-add NET_ADMIN --network lan-a --ip 192.168.10.102 netlab sleep infinity
for c in pc-a pc-a2 gw-a vps; do docker cp mcast_recv.py $c:/ ; done
docker cp mcast_send.py pc-a:/

docker exec gw-a tcpdump -ni eth1 -c 4 igmp                  # 终端 A：看加入组时的 IGMP 报文
docker exec -it pc-a2 python3 /mcast_recv.py 192.168.10.102  # 终端 B
docker exec -it gw-a python3 /mcast_recv.py 192.168.10.254   # 终端 C：gw-a 在 lan-a 的那一侧接收
docker exec -it vps python3 /mcast_recv.py 203.0.113.100     # 终端 D：在路由器另一侧
docker exec pc-a python3 /mcast_send.py 192.168.10.100 1     # 终端 E：发送
```

**第三步：设计题**。一家工厂要把 50 台机床的传感器数据实时送到一台 AI 质检服务器，控制指令必须在 1 毫秒内到达机床，同时办公网络也要访问这些数据。用一段话写出你的网络划分方案（提示：VLAN、防火墙、TSN 或工业以太网、是否用组播）。

**完成标准**

- [ ] pc-a2 和 gw-a 都收到 5 条消息，vps 一条都收不到，并解释原因（两个：TTL=1；gw-a 没有跑组播路由）
- [ ] 在抓包里找到 IGMP membership report，并说明它是谁发的、什么时候发的
- [ ] 完成工厂设计题

### 自测题

1. 1000 个客户要收同一路 10 Mbit/s 的行情，单播和组播各需要发送方有多少上行带宽？
2. 组播为什么大多用 UDP 而不是 TCP？
3. 为什么工业控制更看重「最大延迟」而不是「平均延迟」？

**参考答案**

1. 单播 10 Gbit/s，组播仍是 10 Mbit/s。
2. TCP 是一对一的连接，要对每个接收者单独确认和重传，与「发一份」的思路相矛盾；需要可靠时在应用层自己补序号和重传。
3. 控制循环每一步都必须按时到达，哪怕只有一次迟到，机器就可能出错或停机。

---

[← 第 27 讲](lecture-27.md) · [第六部分：网络类型全景](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l28/) · [第 29 讲 →](../part07-routing-probing/lecture-29.md)
