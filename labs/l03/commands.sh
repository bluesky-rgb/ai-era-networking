#!/usr/bin/env bash
# 第 3 讲：TCP/UDP 与拥塞控制
# 本讲「动手实践」的全部命令汇总，原文和预期结果见 docs/part01-foundations/lecture-03.md
# 请按步骤逐段复制执行、对照输出，不要整个文件一次性运行：
# 有的命令需要两个终端、交互式进入容器，或需要先替换 <尖括号> 里的占位符。
exit 0  # 防止误整体运行
docker network create labnet
docker run -d --name srv --network labnet alpine sh -c "apk add -q iperf3 && iperf3 -s"
docker run -it --rm --name cli --network labnet --cap-add NET_ADMIN alpine sh

# 以下在 cli 容器里执行
apk add -q iperf3 iproute2-tc
iperf3 -c srv -t 10                                   # ① 基准
tc qdisc add dev eth0 root netem delay 20ms
iperf3 -c srv -t 10                                   # ② 加 20ms 延迟
tc qdisc change dev eth0 root netem delay 20ms loss 1%
iperf3 -c srv -t 10                                   # ③ 再加 1% 丢包
iperf3 -c srv -t 10 -u -b 200M                        # ④ 同样条件下的 UDP
