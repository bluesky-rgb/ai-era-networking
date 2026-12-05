#!/usr/bin/env bash
# 第 9 讲：RDMA 原理
# 本讲「动手实践」的全部命令汇总，原文和预期结果见 docs/part03-ai-cluster/lecture-09.md
# 请按步骤逐段复制执行、对照输出，不要整个文件一次性运行：
# 有的命令需要两个终端、交互式进入容器，或需要先替换 <尖括号> 里的占位符。
exit 0  # 防止误整体运行
# 1. 安装 RDMA 用户态工具
sudo apt install -y rdma-core ibverbs-utils perftest rdmacm-utils

# 2. 加载 Soft-RoCE，并绑定到你的网卡（先用 ip link 查网卡名，下面以 eth0 为例）
sudo modprobe rdma_rxe
sudo rdma link add rxe0 type rxe netdev eth0
rdma link show

# 3. 看看这块「RDMA 网卡」
ibv_devices
ibv_devinfo -d rxe0

# 4. 跑一次 RDMA 发送带宽测试
#    终端 A（服务端）
ib_send_bw -d rxe0
#    终端 B（客户端），填 eth0 的 IP；若报 GID 相关错误，两端都加 -x 1 再试
ib_send_bw -d rxe0 <eth0 的 IP>

# 5. 用 rping 看连接建立和数据往返的过程
rping -s -a <eth0 的 IP> -v              # 终端 A
rping -c -a <eth0 的 IP> -v -C 3         # 终端 B
