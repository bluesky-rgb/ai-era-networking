# 第 7 讲：VXLAN、SDN 与云网络

**实践目标：在两个容器之间手工搭一条 VXLAN 隧道，让它们在一个「虚拟网段」里互相 ping 通，并抓包看到「包中包」。**

**核心问题：云上的「虚拟网络」是怎么变出来的？** 在真实的三层网络上，把虚拟机的数据包整个装进另一个包里送过去。

### 核心概念

- **Underlay（承载网）**：第 5–6 讲的物理 Spine-Leaf 网络，只负责把 IP 包送到
- **Overlay（叠加网）**：在 underlay 上用封装「画」出来的虚拟网络，每个租户一张
- **VXLAN**：把一整个二层帧放进 UDP（端口 4789）里传输；带一个 24 位的 VNI 号区分租户，可有约 1600 万个虚拟网络，远超传统 VLAN 的 4094 个
- **VTEP**：负责封装和拆封的端点，可以是交换机、服务器内核或智能网卡
- **开销**：每个包多约 50 字节头部，所以内层 MTU 1500 时，外层至少要 1550
- **SDN（软件定义网络）**：把「决定包怎么走」的控制面集中到控制器，设备只负责按规则转发。云厂商的 VPC、安全组、弹性 IP，本质上都是控制器下发到 VTEP 的规则

### 类比：集装箱

各家公司的货物（租户的包）装进写着编号（VNI）的集装箱，货车和公路（underlay）只看集装箱外面的地址，不关心里面是什么。

### 和 AI 的关系

- 一台 AI 服务器通常有两套网：**前端网络**连存储、管理和用户，常用普通云网络和 overlay；**后端计算网络**只用于 GPU 之间通信，追求极致性能
- GPU 云要在后端网络上做租户隔离时，多把封装和规则卸载到 DPU 或智能网卡上，避免占用 CPU 和增加延迟

### 动手实践

```bash
# 搭 underlay：两台「主机」h1、h2
docker network create --subnet 172.30.0.0/24 underlay
docker run -d --name h1 --cap-add NET_ADMIN --network underlay --ip 172.30.0.11 alpine sleep 1d
docker run -d --name h2 --cap-add NET_ADMIN --network underlay --ip 172.30.0.12 alpine sleep 1d
docker exec h1 apk add -q iproute2 tcpdump
docker exec h2 apk add -q iproute2 tcpdump

# 在两端各建一个 VXLAN 接口（VNI = 100），配上虚拟网段 192.168.100.0/24 的地址
docker exec h1 ip link add vx0 type vxlan id 100 remote 172.30.0.12 dstport 4789 dev eth0
docker exec h1 ip addr add 192.168.100.1/24 dev vx0
docker exec h1 ip link set vx0 up
docker exec h2 ip link add vx0 type vxlan id 100 remote 172.30.0.11 dstport 4789 dev eth0
docker exec h2 ip addr add 192.168.100.2/24 dev vx0
docker exec h2 ip link set vx0 up

# 终端 A：在 h2 的物理接口上抓 VXLAN 包
docker exec h2 tcpdump -ni eth0 -c 4 -e udp port 4789

# 终端 B：从 h1 用虚拟地址 ping h2
docker exec h1 ping -c 3 192.168.100.2

# 做完清理
docker rm -f h1 h2 && docker network rm underlay
```

**完成标准**

- [ ] ping 通 192.168.100.2
- [ ] 在 tcpdump 输出里同时找到外层地址（172.30.0.x）和内层地址（192.168.100.x）以及 VNI 100
- [ ] 用 `docker exec h1 ip -d link show vx0` 查看 vx0 的 MTU，解释它为什么比 eth0 小

### 自测题

1. 为什么 VXLAN 用 UDP 封装，而不是直接定义一个新的三层协议？
2. VXLAN 外层 UDP 的源端口通常由内层包的哈希决定，这是为了配合哪一讲的机制？
3. 为什么 AI 后端计算网络很少直接用软件 overlay？

**参考答案**

1. 现有的 IP 网络和交换机都能直接转发 UDP，不用升级设备。
2. 第 6 讲的 ECMP：不同内层流得到不同源端口，才能分散到多条路径。
3. 封装增加开销和延迟，软件处理还占 CPU，与 RDMA 「绕开 CPU」的目标相反。

---

[← 第 6 讲](lecture-06.md) · [第二部分：数据中心网络](README.md) · [返回目录](../../README.md) · [第 8 讲 →](../part03-ai-cluster/lecture-08.md)
