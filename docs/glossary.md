# 术语表

按主题分组。「首次出现」是课程里第一次提到它的地方，「重点讲解」是讲得最多的那一讲。
在网站上也可以直接用顶部搜索框搜任意术语。


## 基础

| 术语 | 解释 | 在哪学 |
| --- | --- | --- |
| **OSI / TCP/IP 分层**<br>网络分层模型 | 把通信拆成物理、链路、网络、传输、应用等层，每层只管自己的事，靠封装一层层叠加报头。 | 首次出现 [第 1 讲](part01-foundations/lecture-01.md) |
| **MAC 地址**<br>介质访问控制地址 | 网卡的二层地址，只在同一个局域网内有意义，交换机靠它转发。 | 首次出现 [第 1 讲](part01-foundations/lecture-01.md)，重点讲解 [第 2 讲](part01-foundations/lecture-02.md) |
| **IP / CIDR**<br>IP 地址与无类别域间路由 | 三层地址；「/24」这种写法表示前多少位是网络号，决定一个网段有多大。 | 首次出现 [第 2 讲](part01-foundations/lecture-02.md) |
| **ARP**<br>地址解析协议 | 在局域网里用广播问「这个 IP 的 MAC 是多少」，把三层地址翻译成二层地址。 | 首次出现 [第 2 讲](part01-foundations/lecture-02.md)，重点讲解 [第 43 讲](part09-security-kernel-sdn/lecture-43.md) |
| **最长前缀匹配** | 路由器查表时，多条路由同时匹配就选掩码最长、最具体的那条。 | 首次出现 [第 2 讲](part01-foundations/lecture-02.md)，重点讲解 [第 52 讲](part10-hardware-internet/lecture-52.md) |
| **TCP / UDP**<br>传输控制协议 / 用户数据报协议 | TCP 保证可靠、有序，需要握手；UDP 只管发，简单低延迟，可靠性交给上层。 | 首次出现 [第 1 讲](part01-foundations/lecture-01.md)，重点讲解 [第 34 讲](part08-protocols-deep-dive/lecture-34.md) |
| **RTT**<br>往返时延 | 一个包发出去到收到回应的时间，是估算握手开销、窗口大小的基本单位。 | 首次出现 [第 3 讲](part01-foundations/lecture-03.md)，重点讲解 [第 4 讲](part01-foundations/lecture-04.md) |
| **MTU**<br>最大传输单元 | 一个链路一次能承载的最大包长，隧道和封装会吃掉一部分，超了就要分片或丢包。 | 首次出现 [第 7 讲](part02-datacenter/lecture-07.md)，重点讲解 [第 23 讲](part05-complex-scenarios/lecture-23.md) |
| **DNS**<br>域名系统 | 把域名解析成 IP 的分布式数据库，从根到顶级域再到权威服务器逐级查询，带 TTL 缓存。 | 首次出现 [第 1 讲](part01-foundations/lecture-01.md)，重点讲解 [第 38 讲](part08-protocols-deep-dive/lecture-38.md) |
| **TLS**<br>传输层安全协议 | 在 TCP 之上加密和认证，1.3 版本只需 1 个 RTT 握手，靠证书证明服务器身份。 | 首次出现 [第 4 讲](part01-foundations/lecture-04.md)，重点讲解 [第 35 讲](part08-protocols-deep-dive/lecture-35.md) |

## 数据中心

| 术语 | 解释 | 在哪学 |
| --- | --- | --- |
| **Spine-Leaf / Clos**<br>叶脊拓扑 | 每台 Leaf 连所有 Spine，任意两台服务器之间跳数相同、路径多条，是数据中心标准拓扑。 | 首次出现 [第 5 讲](part02-datacenter/lecture-05.md) |
| **ECMP**<br>等价多路径 | 有多条同样好的路径时，按五元组哈希把流量分散到各条路径上。 | 首次出现 [第 5 讲](part02-datacenter/lecture-05.md)，重点讲解 [第 6 讲](part02-datacenter/lecture-06.md) |
| **收敛比**<br>Oversubscription | 下行总带宽与上行总带宽之比；AI 训练网络通常要求 1:1 无收敛。 | 首次出现 [第 5 讲](part02-datacenter/lecture-05.md) |
| **VXLAN / Overlay**<br>虚拟扩展局域网 | 把二层帧封装在 UDP 里跨三层网络传输，让虚拟网络与物理网络解耦。 | 首次出现 [第 7 讲](part02-datacenter/lecture-07.md) |

## AI 集群

| 术语 | 解释 | 在哪学 |
| --- | --- | --- |
| **AllReduce**<br>全规约 | 每张 GPU 贡献一份梯度、最后每张都拿到总和，是数据并行训练最核心的通信操作。 | 首次出现 [第 8 讲](part03-ai-cluster/lecture-08.md) |
| **Ring / Tree 算法**<br>环形与树形集合通信 | Ring 带宽利用好但延迟随节点数增长；Tree 延迟低，适合大规模小消息。 | 首次出现 [第 8 讲](part03-ai-cluster/lecture-08.md) |
| **NCCL**<br>NVIDIA 集合通信库 | GPU 之间做 AllReduce 等集合通信的标准库，会自动选择 NVLink、RDMA 等路径。 | 首次出现 [第 8 讲](part03-ai-cluster/lecture-08.md) |
| **数据/张量/流水线并行**<br>DP / TP / PP | 三种切分大模型训练的方式，对网络的带宽和延迟要求截然不同；TP 通信最密，通常限制在机内。 | 首次出现 [第 8 讲](part03-ai-cluster/lecture-08.md)，重点讲解 [第 11 讲](part03-ai-cluster/lecture-11.md) |
| **RDMA**<br>远程直接内存访问 | 网卡直接读写对端内存，绕过对端 CPU 和内核，延迟低、CPU 开销小。 | 首次出现 [第 1 讲](part01-foundations/lecture-01.md)，重点讲解 [第 9 讲](part03-ai-cluster/lecture-09.md) |
| **InfiniBand**<br>IB | 为高性能计算设计的无损网络，原生支持 RDMA，基于信用的流控。 | 首次出现 [第 1 讲](part01-foundations/lecture-01.md)，重点讲解 [第 10 讲](part03-ai-cluster/lecture-10.md) |
| **RoCE / RoCEv2**<br>基于融合以太网的 RDMA | 在以太网上跑 RDMA；v2 封装在 UDP 4791 里可以跨三层路由。 | 首次出现 [第 1 讲](part01-foundations/lecture-01.md)，重点讲解 [第 10 讲](part03-ai-cluster/lecture-10.md) |
| **PFC**<br>基于优先级的流控 | 交换机缓存将满时让上游暂停某个优先级的流量，实现以太网「不丢包」，但可能引发死锁和拥塞扩散。 | 首次出现 [第 10 讲](part03-ai-cluster/lecture-10.md) |
| **ECN / DCQCN**<br>显式拥塞通知 / 数据中心量化拥塞通知 | 交换机在包上打拥塞标记，发送端收到后降速；DCQCN 是 RoCE 常用的拥塞控制算法。 | 首次出现 [第 10 讲](part03-ai-cluster/lecture-10.md) |
| **Incast**<br>多打一 | 多个发送方同时向一个接收方发数据，瞬间压垮交换机端口缓存，是集合通信的典型瓶颈。 | 首次出现 [第 3 讲](part01-foundations/lecture-03.md)，重点讲解 [第 10 讲](part03-ai-cluster/lecture-10.md) |
| **NVLink / NVSwitch**<br>GPU 高速互联 | 机内 GPU 之间的专用高速链路，带宽比 PCIe 和网卡高一个数量级。 | 首次出现 [第 8 讲](part03-ai-cluster/lecture-08.md)，重点讲解 [第 11 讲](part03-ai-cluster/lecture-11.md) |
| **GPUDirect RDMA** | 网卡直接读写 GPU 显存，数据不经过 CPU 内存中转。 | 首次出现 [第 9 讲](part03-ai-cluster/lecture-09.md) |
| **Ultra Ethernet (UEC)**<br>超以太网联盟 | 为 AI/HPC 改造以太网的行业标准，主张多路径喷洒、选择性重传，降低对 PFC 的依赖。 | 首次出现 [第 6 讲](part02-datacenter/lecture-06.md)，重点讲解 [第 12 讲](part03-ai-cluster/lecture-12.md) |
| **CPO / LPO**<br>共封装光学 / 线性驱动光模块 | 把光引擎挪到交换芯片旁边或去掉 DSP，以降低高速光互联的功耗。 | 首次出现 [第 1 讲](part01-foundations/lecture-01.md)，重点讲解 [第 12 讲](part03-ai-cluster/lecture-12.md) |

## 推理与应用

| 术语 | 解释 | 在哪学 |
| --- | --- | --- |
| **SSE / 流式输出**<br>服务器发送事件 | 基于 HTTP 的单向推送，大模型 API 逐 token 返回结果常用它。 | 首次出现 [第 14 讲](part04-inference-apps/lecture-14.md)，重点讲解 [第 37 讲](part08-protocols-deep-dive/lecture-37.md) |
| **TTFT**<br>首 token 时延 | 从发出请求到收到第一个 token 的时间，衡量推理服务体验的关键指标。 | 首次出现 [第 13 讲](part04-inference-apps/lecture-13.md) |
| **CDN / 边缘**<br>内容分发网络 | 把内容或计算放到离用户近的节点，减少 RTT 与骨干网流量。 | 首次出现 [第 13 讲](part04-inference-apps/lecture-13.md) |
| **MCP**<br>模型上下文协议 | 让 AI 应用以统一方式连接外部工具和数据源的协议。 | 首次出现 [第 1 讲](part01-foundations/lecture-01.md)，重点讲解 [第 14 讲](part04-inference-apps/lecture-14.md) |

## 复杂场景

| 术语 | 解释 | 在哪学 |
| --- | --- | --- |
| **NAT**<br>网络地址转换 | 把内网私有地址改写成公网地址；内网穿透、打洞都是在绕过它的限制。 | 首次出现 [第 1 讲](part01-foundations/lecture-01.md)，重点讲解 [第 15 讲](part05-complex-scenarios/lecture-15.md) |
| **UDP 打洞**<br>Hole punching | 双方借助中间服务器交换地址，同时向对方发包，让各自的 NAT 留下映射从而直连。 | 首次出现 [第 15 讲](part05-complex-scenarios/lecture-15.md)，重点讲解 [第 16 讲](part05-complex-scenarios/lecture-16.md) |
| **WireGuard** | 现代 VPN 协议，配置简单、基于公钥，内核实现性能好。 | 首次出现 [第 16 讲](part05-complex-scenarios/lecture-16.md)，重点讲解 [第 17 讲](part05-complex-scenarios/lecture-17.md) |
| **IPsec** | 工作在三层的加密框架，传统站点到站点 VPN 的标准。 | 首次出现 [第 17 讲](part05-complex-scenarios/lecture-17.md)，重点讲解 [第 18 讲](part05-complex-scenarios/lecture-18.md) |
| **OSPF**<br>开放最短路径优先 | 企业和数据中心内部常用的链路状态路由协议，故障时自动重算最短路径。 | 首次出现 [第 1 讲](part01-foundations/lecture-01.md)，重点讲解 [第 20 讲](part05-complex-scenarios/lecture-20.md) |
| **BGP / AS**<br>边界网关协议 / 自治系统 | 互联网上各个自治系统之间交换路由的协议，按策略而非最短路径选路。 | 首次出现 [第 1 讲](part01-foundations/lecture-01.md)，重点讲解 [第 20 讲](part05-complex-scenarios/lecture-20.md) |
| **路由劫持**<br>BGP hijack | 某个 AS 宣告了不属于自己的前缀（或更具体的前缀），把别人的流量吸过去。 | 首次出现 [第 20 讲](part05-complex-scenarios/lecture-20.md) |
| **策略路由**<br>PBR | 不只看目的地址，而是按源地址、端口等条件选不同的路由表。 | 首次出现 [第 17 讲](part05-complex-scenarios/lecture-17.md)，重点讲解 [第 19 讲](part05-complex-scenarios/lecture-19.md) |
| **conntrack**<br>连接跟踪 | Linux 内核记录每条连接状态的机制，NAT 和有状态防火墙都依赖它。 | 首次出现 [第 15 讲](part05-complex-scenarios/lecture-15.md)，重点讲解 [第 45 讲](part09-security-kernel-sdn/lecture-45.md) |
| **nftables / iptables** | Linux 的包过滤与改写框架；nftables 是新一代，iptables 是旧接口。 | 首次出现 [第 15 讲](part05-complex-scenarios/lecture-15.md)，重点讲解 [第 46 讲](part09-security-kernel-sdn/lecture-46.md) |
| **Kubernetes Service / CNI** | K8s 用 Service 给一组 Pod 提供稳定入口，CNI 插件负责 Pod 之间的网络。 | 首次出现 [第 22 讲](part05-complex-scenarios/lecture-22.md) |

## 网络类型

| 术语 | 解释 | 在哪学 |
| --- | --- | --- |
| **VLAN**<br>虚拟局域网 | 用 802.1Q 标签把一个物理交换网络划成多个隔离的二层广播域。 | 首次出现 [第 7 讲](part02-datacenter/lecture-07.md)，重点讲解 [第 24 讲](part06-network-types/lecture-24.md) |
| **IPv6 / SLAAC** | 128 位地址的新一代 IP；SLAAC 让主机根据路由器通告自己生成地址。 | 首次出现 [第 24 讲](part06-network-types/lecture-24.md)，重点讲解 [第 25 讲](part06-network-types/lecture-25.md) |
| **MPLS**<br>多协议标签交换 | 运营商网络中按标签而不是 IP 转发，用来做 VPN 和流量工程。 | 首次出现 [第 27 讲](part06-network-types/lecture-27.md) |
| **SD-WAN**<br>软件定义广域网 | 在多条链路（专线、宽带、4G/5G）上按应用和实时质量智能选路。 | 首次出现 [第 24 讲](part06-network-types/lecture-24.md)，重点讲解 [第 27 讲](part06-network-types/lecture-27.md) |
| **Anycast**<br>任播 | 多个地点宣告同一个 IP，用户被路由到最近的一处；DNS 和 CDN 广泛使用。 | 首次出现 [第 24 讲](part06-network-types/lecture-24.md)，重点讲解 [第 27 讲](part06-network-types/lecture-27.md) |
| **组播**<br>Multicast | 一份数据发给一组订阅者，网络负责复制，用于行情分发、视频等。 | 首次出现 [第 24 讲](part06-network-types/lecture-24.md)，重点讲解 [第 28 讲](part06-network-types/lecture-28.md) |

## 路由与探测

| 术语 | 解释 | 在哪学 |
| --- | --- | --- |
| **管理距离**<br>Administrative distance | 同一前缀有多个来源（静态、OSPF、BGP）时，路由器先比来源的可信度。 | 首次出现 [第 29 讲](part07-routing-probing/lecture-29.md) |
| **traceroute / TTL** | 逐步增大 TTL，让沿途每一跳都返回超时消息，从而画出路径。 | 首次出现 [第 2 讲](part01-foundations/lecture-02.md)，重点讲解 [第 30 讲](part07-routing-probing/lecture-30.md) |
| **端口扫描** | 向目标的端口发探测包，根据回应判断开放、关闭或被过滤。 | 首次出现 [第 31 讲](part07-routing-probing/lecture-31.md) |

## 流媒体

| 术语 | 解释 | 在哪学 |
| --- | --- | --- |
| **HLS / DASH**<br>基于 HTTP 的自适应流 | 把视频切成小片，播放器按带宽在不同码率之间切换（ABR）。 | 首次出现 [第 33 讲](extra-streaming/lecture-33.md) |
| **WebRTC** | 浏览器内的实时音视频通信，基于 UDP、自带 NAT 穿透和拥塞控制。 | 首次出现 [第 15 讲](part05-complex-scenarios/lecture-15.md)，重点讲解 [第 33 讲](extra-streaming/lecture-33.md) |

## 协议深入

| 术语 | 解释 | 在哪学 |
| --- | --- | --- |
| **拥塞窗口 / BBR**<br>cwnd | TCP 用拥塞窗口控制在途数据量；BBR 按测到的带宽和 RTT 调速，而不是等丢包。 | 首次出现 [第 3 讲](part01-foundations/lecture-03.md)，重点讲解 [第 34 讲](part08-protocols-deep-dive/lecture-34.md) |
| **QUIC / HTTP/3** | 基于 UDP 的传输协议，内置 TLS 1.3，多路流互不阻塞，HTTP/3 跑在它上面。 | 首次出现 [第 1 讲](part01-foundations/lecture-01.md)，重点讲解 [第 36 讲](part08-protocols-deep-dive/lecture-36.md) |
| **队头阻塞**<br>Head-of-line blocking | 一个包丢了，后面所有数据都要等它重传；HTTP/2 在 TCP 层仍有这个问题，QUIC 解决了。 | 首次出现 [第 10 讲](part03-ai-cluster/lecture-10.md)，重点讲解 [第 36 讲](part08-protocols-deep-dive/lecture-36.md) |
| **WebSocket** | 一次 HTTP 升级后建立的双向长连接，适合实时交互。 | 首次出现 [第 37 讲](part08-protocols-deep-dive/lecture-37.md) |
| **NTP / PTP**<br>网络时间协议 / 精确时间协议 | NTP 毫秒级对时；PTP 靠硬件时间戳做到亚微秒，金融和 5G 依赖它。 | 首次出现 [第 39 讲](part08-protocols-deep-dive/lecture-39.md) |
| **MQTT** | 轻量级发布/订阅协议，物联网设备常用，有三级 QoS。 | 首次出现 [第 34 讲](part08-protocols-deep-dive/lecture-34.md)，重点讲解 [第 41 讲](part08-protocols-deep-dive/lecture-41.md) |

## 安全与内核

| 术语 | 解释 | 在哪学 |
| --- | --- | --- |
| **SYN Flood / SYN Cookie** | 用大量半开连接耗尽服务器资源；SYN Cookie 把状态编码进序列号，不再预先分配资源。 | 首次出现 [第 16 讲](part05-complex-scenarios/lecture-16.md)，重点讲解 [第 43 讲](part09-security-kernel-sdn/lecture-43.md) |
| **IDS**<br>入侵检测系统 | 按规则或异常模型分析流量并告警，如 Suricata、Snort。 | 首次出现 [第 44 讲](part09-security-kernel-sdn/lecture-44.md) |
| **零信任**<br>Zero Trust | 不默认信任内网，每次访问都校验身份、设备与权限。 | 首次出现 [第 21 讲](part05-complex-scenarios/lecture-21.md) |
| **NAPI / RSS** | Linux 收包的中断合并与轮询机制；RSS 把不同流分散到多个 CPU 队列。 | 首次出现 [第 45 讲](part09-security-kernel-sdn/lecture-45.md) |
| **eBPF / XDP** | 在内核里安全运行用户写的小程序；XDP 挂在网卡驱动最早的位置，能以极低开销丢弃或转发包。 | 首次出现 [第 45 讲](part09-security-kernel-sdn/lecture-45.md)，重点讲解 [第 46 讲](part09-security-kernel-sdn/lecture-46.md) |
| **SDN / OpenFlow / P4**<br>软件定义网络 | 把控制平面和转发平面分开；OpenFlow 下发流表，P4 能编程定义交换芯片如何解析和处理包。 | 首次出现 [第 7 讲](part02-datacenter/lecture-07.md)，重点讲解 [第 47 讲](part09-security-kernel-sdn/lecture-47.md) |
| **配置即代码**<br>Network as Code | 用模板和版本库描述网络配置，变更经过检查、审核再自动下发。 | 首次出现 [第 48 讲](part09-security-kernel-sdn/lecture-48.md) |

## 硬件与物理

| 术语 | 解释 | 在哪学 |
| --- | --- | --- |
| **SerDes / PAM4** | 交换芯片和光模块的高速串行收发器；PAM4 每个符号携带 2 比特，以信噪比换带宽。 | 首次出现 [第 49 讲](part10-hardware-internet/lecture-49.md) |
| **BER / FEC**<br>误码率 / 前向纠错 | 高速链路一定有误码，靠 FEC 冗余纠错，代价是少量延迟。 | 首次出现 [第 49 讲](part10-hardware-internet/lecture-49.md) |
| **光模块 / DAC / AOC** | 光模块把电信号变成光；DAC 是短距铜缆，AOC 是两端集成光模块的有源光缆。 | 首次出现 [第 49 讲](part10-hardware-internet/lecture-49.md)，重点讲解 [第 50 讲](part10-hardware-internet/lecture-50.md) |
| **单模 / 多模光纤**<br>SMF / MMF | 多模适合百米内短距离，单模能传几公里到上百公里。 | 首次出现 [第 49 讲](part10-hardware-internet/lecture-49.md)，重点讲解 [第 50 讲](part10-hardware-internet/lecture-50.md) |
| **PCIe / NUMA** | 网卡通过 PCIe 连接 CPU；NUMA 下网卡和 GPU 最好挂在同一个 CPU 插槽下。 | 首次出现 [第 51 讲](part10-hardware-internet/lecture-51.md) |
| **SmartNIC / DPU**<br>智能网卡 / 数据处理单元 | 带可编程处理器的网卡，可以卸载虚拟化、存储、安全等工作。 | 首次出现 [第 7 讲](part02-datacenter/lecture-07.md)，重点讲解 [第 51 讲](part10-hardware-internet/lecture-51.md) |
| **交换芯片 / Buffer**<br>ASIC | 交换机的核心芯片，端口共享的片上缓存很小，决定了抗突发能力。 | 首次出现 [第 52 讲](part10-hardware-internet/lecture-52.md) |
| **PUE**<br>电能使用效率 | 数据中心总耗电 ÷ IT 设备耗电，越接近 1 越节能。 | 首次出现 [第 53 讲](part10-hardware-internet/lecture-53.md) |
| **BMC / Redfish** | 服务器的带外管理控制器；Redfish 是用 HTTP/JSON 管理硬件的标准接口。 | 首次出现 [第 53 讲](part10-hardware-internet/lecture-53.md) |
| **VRRP / BFD** | VRRP 让多台路由器共享一个虚拟网关 IP；BFD 用毫秒级心跳快速发现链路故障。 | 首次出现 [第 20 讲](part05-complex-scenarios/lecture-20.md)，重点讲解 [第 54 讲](part10-hardware-internet/lecture-54.md) |
| **QoS / DSCP**<br>服务质量 | 给流量打优先级标记，排队时按优先级和权重调度。 | 首次出现 [第 54 讲](part10-hardware-internet/lecture-54.md) |
| **IXP / Peering / Transit**<br>互联网交换中心 / 对等互联 / 转接 | 运营商之间免费对等交换流量或付费购买转接，构成互联网的商业结构。 | 首次出现 [第 55 讲](part10-hardware-internet/lecture-55.md) |

[返回目录](../README.md)
