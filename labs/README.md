# 实验脚本索引

目录名对应讲次（`l05` = 第 5 讲）。每个脚本的用法写在文件开头的注释里，原理和预期输出见对应讲义。

- 第 2–4、7、9、19、21、25、29、40 讲的实验是一串命令行步骤，已汇总在对应目录的 `commands.sh` 里，请逐段复制执行（文件开头有 `exit 0`，防止整体误运行）；第 1 讲用 Wireshark 图形界面完成，没有脚本
- 第 15–19、21、23、39–41、43 讲的 Docker 实验共用第 15 讲的实验底座：`l15/lab-up.sh` 搭建，`l15/lab-down.sh` 清理
- 第 20 讲用 `l20/frr-lab.sh` 搭建、`l20/frr-down.sh` 清理
- 第 23 讲的 `break.sh` 会在底座里埋 5 个故障，做完排障之前不要打开看
- 第 43、46 讲的脚本需要 root，并应在 `unshare -n` 创建的隔离网络命名空间里运行

| 目录 | 讲次 | 文件 |
| --- | --- | --- |
| — | 第 1 讲 [网络分层——数据包是怎么走的](../docs/part01-foundations/lecture-01.md) | 图形界面实验（Wireshark），步骤见讲义 |
| [l02](l02/) | 第 2 讲 [IP、路由与交换](../docs/part01-foundations/lecture-02.md) | `commands.sh` |
| [l03](l03/) | 第 3 讲 [TCP/UDP 与拥塞控制](../docs/part01-foundations/lecture-03.md) | `commands.sh` |
| [l04](l04/) | 第 4 讲 [DNS、HTTP、TLS](../docs/part01-foundations/lecture-04.md) | `commands.sh` |
| [l05](l05/) | 第 5 讲 [Spine-Leaf 与 Clos 拓扑](../docs/part02-datacenter/lecture-05.md) | `clos.py` |
| [l06](l06/) | 第 6 讲 [ECMP 与负载均衡](../docs/part02-datacenter/lecture-06.md) | `ecmp.py` |
| [l07](l07/) | 第 7 讲 [VXLAN、SDN 与云网络](../docs/part02-datacenter/lecture-07.md) | `commands.sh` |
| [l08](l08/) | 第 8 讲 [集合通信与 AllReduce](../docs/part03-ai-cluster/lecture-08.md) | `ring.py` |
| [l09](l09/) | 第 9 讲 [RDMA 原理](../docs/part03-ai-cluster/lecture-09.md) | `commands.sh` |
| [l10](l10/) | 第 10 讲 [InfiniBand vs RoCE](../docs/part03-ai-cluster/lecture-10.md) | `incast.py` |
| [l11](l11/) | 第 11 讲 [NVLink 与机内互联](../docs/part03-ai-cluster/lecture-11.md) | `tp_cost.py` |
| [l12](l12/) | 第 12 讲 [Ultra Ethernet、光互联与 CPO](../docs/part03-ai-cluster/lecture-12.md) | `retransmit.py` |
| [l13](l13/) | 第 13 讲 [推理服务、边缘与 CDN](../docs/part04-inference-apps/lecture-13.md) | `measure.py`、`mock_llm.py` |
| [l14](l14/) | 第 14 讲 [API、Agent 与 MCP](../docs/part04-inference-apps/lecture-14.md) | `agent_client.py`、`tool_server.py` |
| [l15](l15/) | 第 15 讲 [NAT 与内网穿透（一）](../docs/part05-complex-scenarios/lecture-15.md) | `agent.py`、`lab-down.sh`、`lab-up.sh`、`relay.py` |
| [l16](l16/) | 第 16 讲 [内网穿透（二）——UDP 打洞与 NAT 类型](../docs/part05-complex-scenarios/lecture-16.md) | `peer.py`、`rendezvous.py` |
| [l17](l17/) | 第 17 讲 [VPN（一）——WireGuard 站点互联与远程接入](../docs/part05-complex-scenarios/lecture-17.md) | `wg-site.sh` |
| [l18](l18/) | 第 18 讲 [VPN（二）——Mesh VPN、IPsec 与各类 VPN 对比](../docs/part05-complex-scenarios/lecture-18.md) | `mesh.py` |
| [l19](l19/) | 第 19 讲 [策略路由与双线分流](../docs/part05-complex-scenarios/lecture-19.md) | `commands.sh` |
| [l20](l20/) | 第 20 讲 [动态路由实战——OSPF 故障切换与 BGP 路由劫持](../docs/part05-complex-scenarios/lecture-20.md) | `frr-down.sh`、`frr-lab.sh` |
| [l21](l21/) | 第 21 讲 [防火墙与零信任](../docs/part05-complex-scenarios/lecture-21.md) | `commands.sh` |
| [l22](l22/) | 第 22 讲 [负载均衡与 Kubernetes 网络](../docs/part05-complex-scenarios/lecture-22.md) | `lb.py` |
| [l23](l23/) | 第 23 讲 [综合排障实战](../docs/part05-complex-scenarios/lecture-23.md) | `break.sh` |
| [l24](l24/) | 第 24 讲 [网络类型全景与局域网二层](../docs/part06-network-types/lecture-24.md) | `vlan-lab.sh` |
| [l25](l25/) | 第 25 讲 [IPv6 实战](../docs/part06-network-types/lecture-25.md) | `commands.sh` |
| [l26](l26/) | 第 26 讲 [无线与移动网络——Wi-Fi、4G/5G、卫星、物联网](../docs/part06-network-types/lecture-26.md) | `delay.py` |
| [l27](l27/) | 第 27 讲 [广域网与运营商网络——MPLS、SD-WAN、Anycast](../docs/part06-network-types/lecture-27.md) | `sdwan.py` |
| [l28](l28/) | 第 28 讲 [组播与专用网络——存储、工业、车载](../docs/part06-network-types/lecture-28.md) | `mcast_recv.py`、`mcast_send.py` |
| [l29](l29/) | 第 29 讲 [路由进阶——选路规则、VRF、BGP 流量调度](../docs/part07-routing-probing/lecture-29.md) | `commands.sh` |
| [l30](l30/) | 第 30 讲 [网络探测（一）——自己写 traceroute](../docs/part07-routing-probing/lecture-30.md) | `traceroute.py` |
| [l31](l31/) | 第 31 讲 [网络探测（二）——主机发现与端口扫描](../docs/part07-routing-probing/lecture-31.md) | `discover.py`、`scan.py` |
| [l32](l32/) | 第 32 讲 [网络探测（三）——测量与监控](../docs/part07-routing-probing/lecture-32.md) | `probe.py` |
| [l33](l33/) | 第 33 讲 [流媒体网络——HLS/DASH、RTMP、SRT、WebRTC](../docs/extra-streaming/lecture-33.md) | `abr.py`、`rtp_sim.py` |
| [l34](l34/) | 第 34 讲 [TCP 深度解析](../docs/part08-protocols-deep-dive/lecture-34.md) | `cwnd.py`、`tcp_states.py` |
| [l35](l35/) | 第 35 讲 [TLS 1.3 与证书](../docs/part08-protocols-deep-dive/lecture-35.md) | `make-certs.sh`、`tls_client.py`、`tls_server.py` |
| [l36](l36/) | 第 36 讲 [QUIC 与 HTTP/3](../docs/part08-protocols-deep-dive/lecture-36.md) | `hol.py` |
| [l37](l37/) | 第 37 讲 [HTTP 演进与实时通信](../docs/part08-protocols-deep-dive/lecture-37.md) | `ws_client.py`、`ws_server.py` |
| [l38](l38/) | 第 38 讲 [DNS 深度——解析全过程、记录类型与加密 DNS](../docs/part08-protocols-deep-dive/lecture-38.md) | `dns_query.py`、`dns_server.py` |
| [l39](l39/) | 第 39 讲 [时间同步 NTP 与 PTP](../docs/part08-protocols-deep-dive/lecture-39.md) | `sntp_client.py`、`sntp_server.py` |
| [l40](l40/) | 第 40 讲 [SSH——加密登录、端口转发与跳板](../docs/part08-protocols-deep-dive/lecture-40.md) | `commands.sh` |
| [l41](l41/) | 第 41 讲 [MQTT——物联网的发布 / 订阅](../docs/part08-protocols-deep-dive/lecture-41.md) | `mini_broker.py`、`mqtt_client.py` |
| [l42](l42/) | 第 42 讲 [邮件（SMTP / IMAP）与网络电话（SIP）](../docs/part08-protocols-deep-dive/lecture-42.md) | `sip_call.py`、`smtp_send.py` |
| [l43](l43/) | 第 43 讲 [网络攻击原理与防御](../docs/part09-security-kernel-sdn/lecture-43.md) | `arp_spoof.py`、`synflood_lab.py` |
| [l44](l44/) | 第 44 讲 [入侵检测与流量分析](../docs/part09-security-kernel-sdn/lecture-44.md) | `gen_pcap.py`、`ids.py`、`local.rules` |
| [l45](l45/) | 第 45 讲 [Linux 网络栈内部与性能调优](../docs/part09-security-kernel-sdn/lecture-45.md) | `netcounters.py`、`udp_overflow.py` |
| [l46](l46/) | 第 46 讲 [eBPF 与 XDP——在内核里运行你自己的代码](../docs/part09-security-kernel-sdn/lecture-46.md) | `xdp_lab.py` |
| [l47](l47/) | 第 47 讲 [SDN 与可编程数据平面——OpenFlow、OVS、P4](../docs/part09-security-kernel-sdn/lecture-47.md) | `sdn_sim.py` |
| [l48](l48/) | 第 48 讲 [网络自动化与配置即代码](../docs/part09-security-kernel-sdn/lecture-48.md) | `bgp.j2`、`fabric.yaml`、`netauto.py` |
| [l49](l49/) | 第 49 讲 [物理层——线缆、光纤与信号编码](../docs/part10-hardware-internet/lecture-49.md) | `signal_ber.py` |
| [l50](l50/) | 第 50 讲 [光模块、线缆与布线](../docs/part10-hardware-internet/lecture-50.md) | `optics_plan.py` |
| [l51](l51/) | 第 51 讲 [网卡、PCIe 与服务器内部](../docs/part10-hardware-internet/lecture-51.md) | `pcie_nic.py` |
| [l52](l52/) | 第 52 讲 [交换机与路由器的内部](../docs/part10-hardware-internet/lecture-52.md) | `switch_internals.py` |
| [l53](l53/) | 第 53 讲 [机房与数据中心物理基础设施](../docs/part10-hardware-internet/lecture-53.md) | `rack_plan.py`、`redfish_mock.py` |
| [l54](l54/) | 第 54 讲 [高可用与 QoS](../docs/part10-hardware-internet/lecture-54.md) | `qos_ha.py` |
| [l55](l55/) | 第 55 讲 [接入网、传输网与互联网的结构](../docs/part10-hardware-internet/lecture-55.md) | `internet_policy.py` |
| [capstone](capstone/) | [毕业项目](../docs/capstone.md) | `capstone_calc.py` |

[返回目录](../README.md)
