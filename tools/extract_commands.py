#!/usr/bin/env python3
"""把没有独立脚本的讲次，其「动手实践」里的 shell 命令汇总成 labs/lNN/commands.sh。"""
import glob, os, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
made = []
for f in sorted(glob.glob(f"{ROOT}/docs/*/lecture-*.md")):
    n = int(re.search(r"lecture-(\d+)", f).group(1))
    d = f"{ROOT}/labs/l{n:02d}"
    if os.path.isdir(d) and any(x != "commands.sh" for x in os.listdir(d)):
        continue
    md = open(f, encoding="utf-8").read()
    title = re.search(r"^# (.+)$", md, re.M).group(1)
    sec = re.search(r"^### 动手实践\n(.*?)(?=^### |\Z)", md, re.S | re.M)
    if not sec:
        continue
    out, label = [], None
    for m in re.finditer(r"^\*\*(.+?)\*\*|^```(?:bash|sh)?\n(.*?)^```", sec.group(1), re.S | re.M):
        if m.group(1):
            label = m.group(1).rstrip("：:。")
        elif m.group(2) is not None and m.group(2).strip():
            if label:
                out.append(f"\n# ==== {label} ====")
                label = None
            out.append(m.group(2).rstrip())
    if not out:
        continue
    rel = os.path.relpath(f, ROOT)
    head = (f"#!/usr/bin/env bash\n# {title}\n# 本讲「动手实践」的全部命令汇总，原文和预期结果见 {rel}\n"
            "# 请按步骤逐段复制执行、对照输出，不要整个文件一次性运行：\n"
            "# 有的命令需要两个终端、交互式进入容器，或需要先替换 <尖括号> 里的占位符。\nexit 0  # 防止误整体运行\n")
    os.makedirs(d, exist_ok=True)
    open(f"{d}/commands.sh", "w", encoding="utf-8").write(head + "\n".join(out) + "\n")
    made.append(n)
print("生成 commands.sh：", made)
