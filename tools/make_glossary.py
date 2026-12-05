#!/usr/bin/env python3
"""根据 tools/glossary_terms.py 生成 docs/glossary.md：每个术语链接到首次出现和讲得最多的那一讲。"""
import glob, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from glossary_terms import TERMS
files = sorted(glob.glob(f"{ROOT}/docs/*/lecture-*.md"), key=lambda f: int(re.search(r"(\d+)\.md", f).group(1)))
docs = []
for f in files:
    s = open(f, encoding="utf-8").read()
    n = int(re.search(r"(\d+)\.md", f).group(1))
    docs.append((n, os.path.relpath(f, f"{ROOT}/docs"), s))
# 按讲次计数选「重点讲解」不准时，在这里手工指定
MAIN = {"OSI / TCP/IP 分层": 1, "MAC 地址": 2, "TCP / UDP": 34, "CDN / 边缘": 13, "BGP / AS": 20,
        "WireGuard": 17, "GPUDirect RDMA": 9}
def link(n, rel): return f"[第 {n} 讲]({rel})"
out = ["# 术语表", "",
       "按主题分组。「首次出现」是课程里第一次提到它的地方，「重点讲解」是讲得最多的那一讲。",
       "在网站上也可以直接用顶部搜索框搜任意术语。", ""]
cat = None
for c, t, cn, d, k in TERMS:
    if c != cat:
        out += ["", f"## {c}", "", "| 术语 | 解释 | 在哪学 |", "| --- | --- | --- |"]
        cat = c
    counts = [(s.count(k), n, rel) for n, rel, s in docs if k in s]
    first = counts[0]; most = max(counts, key=lambda x: (x[0], -x[1]))
    if t in MAIN:
        most = next((0, n, rel) for n, rel, _ in docs if n == MAIN[t])
    where = "首次出现 " + link(first[1], first[2])
    if most[1] != first[1]:
        where += "，重点讲解 " + link(most[1], most[2])
    name = f"**{t}**" + (f"<br>{cn}" if cn else "")
    out.append(f"| {name} | {d} | {where} |")
out += ["", "[返回目录](../README.md)", ""]
open(f"{ROOT}/docs/glossary.md", "w", encoding="utf-8").write("\n".join(out))
print("术语数：", len(TERMS))
