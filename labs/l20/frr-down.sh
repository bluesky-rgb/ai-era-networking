#!/bin/bash
docker rm -f r1 r2 r3 h1 h3 2>/dev/null
docker network rm net12 net13 net23 lan1 lan3 2>/dev/null
echo "已清理"
