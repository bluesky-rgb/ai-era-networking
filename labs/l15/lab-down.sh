#!/bin/bash
# 清理第五部分的所有实验容器和网络
docker rm -f vps gw-a gw-b pc-a pc-b 2>/dev/null
docker network rm wan lan-a lan-b isp2 2>/dev/null
echo "已清理"
