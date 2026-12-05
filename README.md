# AI 时代网络学习系列

> 在线阅读：网站版（含全文搜索、目录导航、图表渲染）由 `tools/build_site.py` 生成，通过 GitHub Actions 自动部署到 GitHub Pages：https://bluesky-rgb.github.io/ai-era-networking/

> 一套以动手实验为主线的计算机网络课程：从「一个包怎么走」出发，一路讲到几万张 GPU 的 AI 集群网络、协议原理、安全与内核、硬件与互联网结构。共 **10 个部分、55 讲 + 1 个毕业项目**，配 **70 个实验脚本**和 10 份命令汇总。

## 主线

整个系列围绕一个问题展开：

> **一次大模型训练或一次推理请求里，数据是怎么在网络中流动的？瓶颈在哪里，出了问题怎么查？**

为了回答它，课程沿着「一个包的旅程」由内向外、由浅入深推进：

```mermaid
flowchart TB
  P1["第一部分 网络基础<br/>一个包怎么走（1–4）"] --> P2["第二部分 数据中心网络<br/>几万台服务器怎么连（5–7）"]
  P2 --> P3["第三部分 AI 集群网络<br/>GPU 之间为什么要特殊的网（8–12）"]
  P3 --> P4["第四部分 推理与应用<br/>模型怎么服务到用户（13–14）"]
  P4 --> P5["第五部分 复杂网络场景<br/>穿透、VPN、路由、防火墙、排障（15–23）"]
  P5 --> P6["第六部分 网络类型全景（24–28）"]
  P6 --> P7["第七部分 路由进阶与网络探测（29–32）"]
  P7 --> X["扩展讲 流媒体网络（33）"]
  X --> P8["第八部分 协议原理深入<br/>TCP、TLS、QUIC、DNS、SSH……（34–42）"]
  P8 --> P9["第九部分 安全、内核与可编程网络（43–48）"]
  P9 --> P10["第十部分 硬件、物理设施与互联网结构（49–55）"]
  P10 --> C["毕业项目<br/>为 2048 卡集群写网络设计说明"]
```

- **第一到第四部分是主干**：先建立分层和路由的基本功，再理解数据中心和 AI 集群的网络，最后落到推理服务。第三部分是重点，但它建立在前两部分之上
- **第五到第七部分是实战与广度**：真实世界里最常遇到的复杂场景，以及各种网络类型、路由与探测
- **第八到第十部分是纵深**：协议为什么这样设计、怎么被攻击和防御、内核和硬件怎么承载这一切
- **毕业项目**把全部内容串起来：用计算器算出一个 2048 卡集群的交换机、光模块、通信时间、机房功耗和故障频率，再回答 18 个设计问题

### 三条学习路线

| 路线 | 适合 | 讲次 |
| --- | --- | --- |
| **必修主线**（约 6 周） | 所有人 | [1](docs/part01-foundations/lecture-01.md)、[2](docs/part01-foundations/lecture-02.md)、[3](docs/part01-foundations/lecture-03.md)、[4](docs/part01-foundations/lecture-04.md)、[5](docs/part02-datacenter/lecture-05.md)、[6](docs/part02-datacenter/lecture-06.md)、[8](docs/part03-ai-cluster/lecture-08.md)、[9](docs/part03-ai-cluster/lecture-09.md)、[10](docs/part03-ai-cluster/lecture-10.md)、[13](docs/part04-inference-apps/lecture-13.md)、[15](docs/part05-complex-scenarios/lecture-15.md)、[17](docs/part05-complex-scenarios/lecture-17.md)、[20](docs/part05-complex-scenarios/lecture-20.md)、[23](docs/part05-complex-scenarios/lecture-23.md)、[34](docs/part08-protocols-deep-dive/lecture-34.md)、[36](docs/part08-protocols-deep-dive/lecture-36.md) + 毕业项目 |
| **AI 基础设施方向** | 做训练 / 推理平台、GPU 集群 | 必修主线 + [7](docs/part02-datacenter/lecture-07.md)、[11](docs/part03-ai-cluster/lecture-11.md)、[12](docs/part03-ai-cluster/lecture-12.md)、[14](docs/part04-inference-apps/lecture-14.md)、[45](docs/part09-security-kernel-sdn/lecture-45.md)、[46](docs/part09-security-kernel-sdn/lecture-46.md)、[49](docs/part10-hardware-internet/lecture-49.md)、[50](docs/part10-hardware-internet/lecture-50.md)、[51](docs/part10-hardware-internet/lecture-51.md)、[52](docs/part10-hardware-internet/lecture-52.md)、[53](docs/part10-hardware-internet/lecture-53.md)、[54](docs/part10-hardware-internet/lecture-54.md) |
| **运维与安全方向** | 网络 / 系统运维、SRE、安全 | 必修主线 + [16](docs/part05-complex-scenarios/lecture-16.md)、[18](docs/part05-complex-scenarios/lecture-18.md)、[19](docs/part05-complex-scenarios/lecture-19.md)、[21](docs/part05-complex-scenarios/lecture-21.md)、[22](docs/part05-complex-scenarios/lecture-22.md)、[29](docs/part07-routing-probing/lecture-29.md)、[30](docs/part07-routing-probing/lecture-30.md)、[31](docs/part07-routing-probing/lecture-31.md)、[32](docs/part07-routing-probing/lecture-32.md)、[35](docs/part08-protocols-deep-dive/lecture-35.md)、[38](docs/part08-protocols-deep-dive/lecture-38.md)、[40](docs/part08-protocols-deep-dive/lecture-40.md)、[43](docs/part09-security-kernel-sdn/lecture-43.md)、[44](docs/part09-security-kernel-sdn/lecture-44.md)、[47](docs/part09-security-kernel-sdn/lecture-47.md)、[48](docs/part09-security-kernel-sdn/lecture-48.md)、[54](docs/part10-hardware-internet/lecture-54.md)、[55](docs/part10-hardware-internet/lecture-55.md) |

每一讲的固定结构：**实践目标 → 核心问题 → 概念 / 使用场景 → 交互流程与关键机制 → 动手实践（含完成标准）→ 自测题与参考答案**。先看实践目标，带着问题读，做完实验再答自测题。

## 快速开始

1. 阅读[学习指南与路线图](docs/guide.md)，准备实验环境（Python 3、Docker、Wireshark，第 9–10 讲需要一台 Linux 虚拟机）
2. 从[第 1 讲](docs/part01-foundations/lecture-01.md)开始，每讲末尾都有「上一讲 / 下一讲」导航
3. 实验脚本在 [`labs/`](labs/) 目录，按讲次编号；讲义里的代码与脚本内容一致
4. 网站版有 7 个可视化互动实验（封装、路由查表、拥塞控制、ECMP、Ring AllReduce、Incast/PFC/ECN、队头阻塞），拖滑块就能看到机制如何运作，代码在 `tools/sims.js`
5. 遇到不认识的缩写，查[术语表](docs/glossary.md)：79 个常用术语，每个都标了在哪一讲学

```bash
git clone <本仓库地址>
cd ai-era-networking/labs/l05
python3 clos.py 1024 64          # 例：第 5 讲的 Spine-Leaf 设计计算器
```

## 完整目录

### [第一部分：网络基础](docs/part01-foundations/README.md)

| 讲 | 主题 | 实验 |
| --- | --- | --- |
| 1 | [网络分层——数据包是怎么走的](docs/part01-foundations/lecture-01.md) | Wireshark 图形界面 |
| 2 | [IP、路由与交换](docs/part01-foundations/lecture-02.md) | [l02](labs/l02/)（命令汇总） |
| 3 | [TCP/UDP 与拥塞控制](docs/part01-foundations/lecture-03.md) | [l03](labs/l03/)（命令汇总） |
| 4 | [DNS、HTTP、TLS](docs/part01-foundations/lecture-04.md) | [l04](labs/l04/)（命令汇总） |

### [第二部分：数据中心网络](docs/part02-datacenter/README.md)

| 讲 | 主题 | 实验 |
| --- | --- | --- |
| 5 | [Spine-Leaf 与 Clos 拓扑](docs/part02-datacenter/lecture-05.md) | [l05](labs/l05/) |
| 6 | [ECMP 与负载均衡](docs/part02-datacenter/lecture-06.md) | [l06](labs/l06/) |
| 7 | [VXLAN、SDN 与云网络](docs/part02-datacenter/lecture-07.md) | [l07](labs/l07/)（命令汇总） |

### [第三部分：AI 集群网络（重点）](docs/part03-ai-cluster/README.md)

| 讲 | 主题 | 实验 |
| --- | --- | --- |
| 8 | [集合通信与 AllReduce](docs/part03-ai-cluster/lecture-08.md) | [l08](labs/l08/) |
| 9 | [RDMA 原理](docs/part03-ai-cluster/lecture-09.md) | [l09](labs/l09/)（命令汇总） |
| 10 | [InfiniBand vs RoCE](docs/part03-ai-cluster/lecture-10.md) | [l10](labs/l10/) |
| 11 | [NVLink 与机内互联](docs/part03-ai-cluster/lecture-11.md) | [l11](labs/l11/) |
| 12 | [Ultra Ethernet、光互联与 CPO](docs/part03-ai-cluster/lecture-12.md) | [l12](labs/l12/) |

### [第四部分：推理与应用](docs/part04-inference-apps/README.md)

| 讲 | 主题 | 实验 |
| --- | --- | --- |
| 13 | [推理服务、边缘与 CDN](docs/part04-inference-apps/lecture-13.md) | [l13](labs/l13/) |
| 14 | [API、Agent 与 MCP](docs/part04-inference-apps/lecture-14.md) | [l14](labs/l14/) |

### [第五部分：复杂网络场景](docs/part05-complex-scenarios/README.md)

| 讲 | 主题 | 实验 |
| --- | --- | --- |
| 15 | [NAT 与内网穿透（一）](docs/part05-complex-scenarios/lecture-15.md) | [l15](labs/l15/) |
| 16 | [内网穿透（二）——UDP 打洞与 NAT 类型](docs/part05-complex-scenarios/lecture-16.md) | [l16](labs/l16/) |
| 17 | [VPN（一）——WireGuard 站点互联与远程接入](docs/part05-complex-scenarios/lecture-17.md) | [l17](labs/l17/) |
| 18 | [VPN（二）——Mesh VPN、IPsec 与各类 VPN 对比](docs/part05-complex-scenarios/lecture-18.md) | [l18](labs/l18/) |
| 19 | [策略路由与双线分流](docs/part05-complex-scenarios/lecture-19.md) | [l19](labs/l19/)（命令汇总） |
| 20 | [动态路由实战——OSPF 故障切换与 BGP 路由劫持](docs/part05-complex-scenarios/lecture-20.md) | [l20](labs/l20/) |
| 21 | [防火墙与零信任](docs/part05-complex-scenarios/lecture-21.md) | [l21](labs/l21/)（命令汇总） |
| 22 | [负载均衡与 Kubernetes 网络](docs/part05-complex-scenarios/lecture-22.md) | [l22](labs/l22/) |
| 23 | [综合排障实战](docs/part05-complex-scenarios/lecture-23.md) | [l23](labs/l23/) |

### [第六部分：网络类型全景](docs/part06-network-types/README.md)

| 讲 | 主题 | 实验 |
| --- | --- | --- |
| 24 | [网络类型全景与局域网二层](docs/part06-network-types/lecture-24.md) | [l24](labs/l24/) |
| 25 | [IPv6 实战](docs/part06-network-types/lecture-25.md) | [l25](labs/l25/)（命令汇总） |
| 26 | [无线与移动网络——Wi-Fi、4G/5G、卫星、物联网](docs/part06-network-types/lecture-26.md) | [l26](labs/l26/) |
| 27 | [广域网与运营商网络——MPLS、SD-WAN、Anycast](docs/part06-network-types/lecture-27.md) | [l27](labs/l27/) |
| 28 | [组播与专用网络——存储、工业、车载](docs/part06-network-types/lecture-28.md) | [l28](labs/l28/) |

### [第七部分：路由进阶与网络探测](docs/part07-routing-probing/README.md)

| 讲 | 主题 | 实验 |
| --- | --- | --- |
| 29 | [路由进阶——选路规则、VRF、BGP 流量调度](docs/part07-routing-probing/lecture-29.md) | [l29](labs/l29/)（命令汇总） |
| 30 | [网络探测（一）——自己写 traceroute](docs/part07-routing-probing/lecture-30.md) | [l30](labs/l30/) |
| 31 | [网络探测（二）——主机发现与端口扫描](docs/part07-routing-probing/lecture-31.md) | [l31](labs/l31/) |
| 32 | [网络探测（三）——测量与监控](docs/part07-routing-probing/lecture-32.md) | [l32](labs/l32/) |

### [扩展讲：流媒体网络](docs/extra-streaming/README.md)

| 讲 | 主题 | 实验 |
| --- | --- | --- |
| 33 | [流媒体网络——HLS/DASH、RTMP、SRT、WebRTC](docs/extra-streaming/lecture-33.md) | [l33](labs/l33/) |

### [第八部分：协议原理深入](docs/part08-protocols-deep-dive/README.md)

| 讲 | 主题 | 实验 |
| --- | --- | --- |
| 34 | [TCP 深度解析](docs/part08-protocols-deep-dive/lecture-34.md) | [l34](labs/l34/) |
| 35 | [TLS 1.3 与证书](docs/part08-protocols-deep-dive/lecture-35.md) | [l35](labs/l35/) |
| 36 | [QUIC 与 HTTP/3](docs/part08-protocols-deep-dive/lecture-36.md) | [l36](labs/l36/) |
| 37 | [HTTP 演进与实时通信](docs/part08-protocols-deep-dive/lecture-37.md) | [l37](labs/l37/) |
| 38 | [DNS 深度——解析全过程、记录类型与加密 DNS](docs/part08-protocols-deep-dive/lecture-38.md) | [l38](labs/l38/) |
| 39 | [时间同步 NTP 与 PTP](docs/part08-protocols-deep-dive/lecture-39.md) | [l39](labs/l39/) |
| 40 | [SSH——加密登录、端口转发与跳板](docs/part08-protocols-deep-dive/lecture-40.md) | [l40](labs/l40/)（命令汇总） |
| 41 | [MQTT——物联网的发布 / 订阅](docs/part08-protocols-deep-dive/lecture-41.md) | [l41](labs/l41/) |
| 42 | [邮件（SMTP / IMAP）与网络电话（SIP）](docs/part08-protocols-deep-dive/lecture-42.md) | [l42](labs/l42/) |

### [第九部分：安全攻防、内核与可编程网络](docs/part09-security-kernel-sdn/README.md)

| 讲 | 主题 | 实验 |
| --- | --- | --- |
| 43 | [网络攻击原理与防御](docs/part09-security-kernel-sdn/lecture-43.md) | [l43](labs/l43/) |
| 44 | [入侵检测与流量分析](docs/part09-security-kernel-sdn/lecture-44.md) | [l44](labs/l44/) |
| 45 | [Linux 网络栈内部与性能调优](docs/part09-security-kernel-sdn/lecture-45.md) | [l45](labs/l45/) |
| 46 | [eBPF 与 XDP——在内核里运行你自己的代码](docs/part09-security-kernel-sdn/lecture-46.md) | [l46](labs/l46/) |
| 47 | [SDN 与可编程数据平面——OpenFlow、OVS、P4](docs/part09-security-kernel-sdn/lecture-47.md) | [l47](labs/l47/) |
| 48 | [网络自动化与配置即代码](docs/part09-security-kernel-sdn/lecture-48.md) | [l48](labs/l48/) |

### [第十部分：硬件、物理基础设施与互联网结构](docs/part10-hardware-internet/README.md)

| 讲 | 主题 | 实验 |
| --- | --- | --- |
| 49 | [物理层——线缆、光纤与信号编码](docs/part10-hardware-internet/lecture-49.md) | [l49](labs/l49/) |
| 50 | [光模块、线缆与布线](docs/part10-hardware-internet/lecture-50.md) | [l50](labs/l50/) |
| 51 | [网卡、PCIe 与服务器内部](docs/part10-hardware-internet/lecture-51.md) | [l51](labs/l51/) |
| 52 | [交换机与路由器的内部](docs/part10-hardware-internet/lecture-52.md) | [l52](labs/l52/) |
| 53 | [机房与数据中心物理基础设施](docs/part10-hardware-internet/lecture-53.md) | [l53](labs/l53/) |
| 54 | [高可用与 QoS](docs/part10-hardware-internet/lecture-54.md) | [l54](labs/l54/) |
| 55 | [接入网、传输网与互联网的结构](docs/part10-hardware-internet/lecture-55.md) | [l55](labs/l55/) |

### [毕业项目：给一个 AI 集群写网络设计说明](docs/capstone.md)

计算器脚本：[labs/capstone](labs/capstone/)

## 实验说明

- 标注「已实测」的脚本都在 Linux（Python 3.13）上实际运行过，讲义中贴出了真实输出，可用来对照
- 需要 Docker、真实网卡、交换机或云资源的实验只做过语法检查，讲义中标注为「未在本机实测」
- 第 43 讲的攻击实验只能在自己搭建的隔离环境里进行（Docker 网络或 `unshare -n` 创建的网络命名空间）
- 实验脚本索引见 [labs/README.md](labs/README.md)

## 仓库结构

```text
README.md            本文件：主线、学习路线与完整目录
docs/guide.md        学习指南、实验环境、实验总览与系列路线图
docs/partNN-*/       各部分讲义，每部分一个 README 和若干 lecture-NN.md
docs/extra-streaming/扩展讲（第 33 讲）
docs/capstone.md     毕业项目
docs/glossary.md     术语表
tools/               网站生成器（build_site.py）与辅助脚本
labs/lNN/            第 NN 讲的实验脚本
labs/capstone/       毕业项目计算器
```
