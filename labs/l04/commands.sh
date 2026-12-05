#!/usr/bin/env bash
# 第 4 讲：DNS、HTTP、TLS
# 本讲「动手实践」的全部命令汇总，原文和预期结果见 docs/part01-foundations/lecture-04.md
# 请按步骤逐段复制执行、对照输出，不要整个文件一次性运行：
# 有的命令需要两个终端、交互式进入容器，或需要先替换 <尖括号> 里的占位符。
exit 0  # 防止误整体运行
# 1. 看 DNS 解析的完整链条（根 → .com → 权威）
dig +trace example.com

# 2. 看 TTL：连续运行两次，第二列的数字会变小
dig example.com

# 3. 分段计时（每一项是从开始到该阶段结束的累计时间）
curl -o /dev/null -s -w "DNS:%{time_namelookup} TCP:%{time_connect} TLS:%{time_appconnect} 首字节:%{time_starttransfer} 总计:%{time_total}\n" https://www.example.com

# 4. 看 TLS 版本、证书和 HTTP 版本
curl -v -o /dev/null https://www.example.com 2>&1 | grep -E "SSL connection|subject:|issuer:|HTTP/"
