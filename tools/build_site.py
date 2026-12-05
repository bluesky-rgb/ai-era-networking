#!/usr/bin/env python3
"""把仓库里的讲义和实验脚本生成一个静态网站（输出到 _site/），用于 GitHub Pages。
用法：pip install markdown-it-py && python3 tools/build_site.py
（用 markdown-it：它遵循 CommonMark，渲染结果和 GitHub 一致）
"""
import hashlib, html, json, os, re, shutil
import sys
from markdown_it import MarkdownIt

MD = MarkdownIt("commonmark", {"html": True}).enable("table")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "_site")
SITE_TITLE = "AI 时代网络学习系列"
REPO = "https://github.com/bluesky-rgb/ai-era-networking"
TOTAL = 55

PARTS = [  # 目录名, 显示名, 讲次
    ("part01-foundations", "第一部分 网络基础", range(1, 5)),
    ("part02-datacenter", "第二部分 数据中心网络", range(5, 8)),
    ("part03-ai-cluster", "第三部分 AI 集群网络", range(8, 13)),
    ("part04-inference-apps", "第四部分 推理与应用", range(13, 15)),
    ("part05-complex-scenarios", "第五部分 复杂网络场景", range(15, 24)),
    ("part06-network-types", "第六部分 网络类型全景", range(24, 29)),
    ("part07-routing-probing", "第七部分 路由进阶与网络探测", range(29, 33)),
    ("extra-streaming", "扩展讲 流媒体网络", range(33, 34)),
    ("part08-protocols-deep-dive", "第八部分 协议原理深入", range(34, 43)),
    ("part09-security-kernel-sdn", "第九部分 安全、内核与可编程网络", range(43, 49)),
    ("part10-hardware-internet", "第十部分 硬件、物理设施与互联网", range(49, 56)),
]

def read(p): return open(os.path.join(ROOT, p), encoding="utf-8").read()

def title_of(md):
    m = re.search(r"^# (.+)$", md, re.M)
    return m.group(1).strip() if m else ""

LECT = {}   # n -> (part_dir, part_name, title, short_title)
for d, name, ns in PARTS:
    for n in ns:
        t = title_of(read(f"docs/{d}/lecture-{n:02d}.md"))
        LECT[n] = (d, name, t, t.split("：", 1)[-1])

# 互动实验：名字, 所在讲次, 标题, 一句话说明（实现见 tools/sims.js）
SIMS = [
    ("encap", [1], "数据包的封装之旅", "一步一步看一个网页请求怎样被层层包装，在交换机和路由器那里被读取、改写，最后在服务器上被拆开。"),
    ("lpm", [2], "路由器怎样查路由表", "输入一个目的 IP，看路由器怎样把它和路由表的每一条逐位比较，再选出前缀最长的那条。"),
    ("cwnd", [3, 34], "拥塞窗口的三种性格：Reno、CUBIC、BBR", "同一条链路上对比三种拥塞控制算法。调整管道容量、缓存大小和随机丢包率，看谁能把带宽用满。"),
    ("ecmp", [6], "ECMP 哈希冲突", "几条大流按哈希分到多条等价路径上。看看运气不好时流撞在一起，整体带宽会损失多少。"),
    ("ring", [8], "Ring AllReduce 分步演示", "看每张 GPU 怎样只和邻居通信，就让所有人都拿到梯度总和，以及为什么规模变大时它几乎不变慢。"),
    ("incast", [10], "多打一拥塞：丢包、PFC 还是 ECN", "多个发送方同时发给一个接收方。切换三种处理方式，看队列、丢包，以及和这件事无关的「无辜流量」会怎样。"),
    ("hol", [36], "队头阻塞：TCP 对比 QUIC", "4 个文件在同一条连接上传输，丢一个包会怎样？上面是 TCP，下面是 QUIC，同时播放对比。"),
]

def sim_block(key, title, intro, link=""):
    return (f'<div class="sim-wrap"><span class="sim-tag">互动实验</span>'
            f'<p class="sim-intro">{intro}{link}</p><div class="sim" data-sim="{key}"></div></div>')

def slug(text):
    return "s-" + hashlib.md5(text.encode()).hexdigest()[:8]

def strip_footer(md):
    """去掉 Markdown 末尾的「上一讲 / 下一讲」导航，网站用自己的导航卡片代替。"""
    return re.sub(r"\n---\n\n[^\n]*返回目录[^\n]*\n*$", "\n", md)

def md_to_html(md):
    body = MD.render(md)
    seen = {}
    def hid(m):
        text = re.sub("<.*?>", "", m.group(2)); i = slug(text)
        seen[i] = seen.get(i, 0) + 1
        if seen[i] > 1: i += f"-{seen[i]}"
        return f'<h{m.group(1)} id="{i}">{m.group(2)}</h{m.group(1)}>'
    body = re.sub(r"<h([2-4])>(.*?)</h\1>", hid, body)
    body = re.sub(r'<pre><code class="language-mermaid">(.*?)</code></pre>',
                  lambda m: f'<pre class="mermaid">{m.group(1)}</pre>', body, flags=re.S)
    body = body.replace("<li>[ ] ", '<li class="task"><input type="checkbox" aria-label="完成"> ')
    body = body.replace("<li>[x] ", '<li class="task"><input type="checkbox" checked aria-label="完成"> ')
    body = re.sub(r'<pre><code( class="language-[\w-]+")?>',
                  lambda m: f'<div class="code"><button class="copy" type="button">复制</button><pre><code{m.group(1) or ""}>', body)
    body = body.replace("</code></pre>", "</code></pre></div>")
    body = body.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
    def fix(m):
        href = m.group(1)
        if href.startswith(("http", "#", "mailto")): return m.group(0)
        href = re.sub(r"README\.md(#|$)", r"index.html\1", href)
        href = re.sub(r"\.md(#|$)", r".html\1", href)
        if href.endswith("/"): href += "index.html"
        return f'href="{href}"'
    return re.sub(r'href="([^"]+)"', fix, body)

def enhance_lecture(body):
    """讲义页面的可读性处理：目标/问题做成提示框，参考答案折叠，生成本讲目录。"""
    body = re.sub(r"<p><strong>实践目标：?(.*?)</strong>(.*?)</p>",
                  r'<div class="callout goal"><div class="label">本讲目标</div><p>\1\2</p></div>', body, count=1, flags=re.S)
    body = re.sub(r"<p><strong>核心问题：?(.*?)</strong>(.*?)</p>",
                  r'<div class="callout question"><div class="label">核心问题</div><p><strong>\1</strong>\2</p></div>', body, count=1, flags=re.S)
    # 参考答案：从「参考答案」段落一直到下一个标题或分隔线
    body = re.sub(r"<p><strong>参考答案</strong>(.*?)</p>(.*?)(?=<h[1-3]|<hr|$)",
                  lambda m: f'<details class="answer"><summary>查看参考答案{html.escape(re.sub("<.*?>", "", m.group(1)))}</summary>{m.group(2)}</details>',
                  body, count=1, flags=re.S)
    toc = re.findall(r'<h3 id="([^"]+)">(.*?)</h3>', body)
    return body, toc

def text_of(md):
    t = re.sub(r"```.*?```", " ", md, flags=re.S)
    t = re.sub(r"[#*`|>\[\]()_-]+", " ", t)
    return re.sub(r"\s+", " ", t)

def minutes(md):
    chars = len(re.sub(r"```.*?```", "", md, flags=re.S))
    return max(3, round(chars / 450))   # 中文阅读约每分钟 450 字，代码不计

def sidebar(prefix, current):
    def a(href, label, key, cls=""):
        cur = " aria-current=page" if current == key else ""
        return f'<a class="{cls}" href="{prefix}{href}"{cur}>{label}</a>'
    out = [a("index.html", "首页与主线", "home", "top-link"),
           a("docs/guide.html", "学习指南与路线图", "guide", "top-link"),
           a("sims/index.html", "互动实验", "sims", "top-link"),
           a("docs/glossary.html", "术语表", "glossary", "top-link")]
    for d, name, ns in PARTS:
        open_ = " open" if any(current == n for n in ns) or current == d else ""
        items = "".join(f'<a class="lec" data-n="{n}" href="{prefix}docs/{d}/lecture-{n:02d}.html"{" aria-current=page" if current == n else ""}>'
                        f'<span class="n">{n}</span><span class="t">{html.escape(LECT[n][3])}</span></a>' for n in ns)
        done = f'<span class="pc" data-part="{",".join(map(str, ns))}"></span>'
        out.append(f'<details{open_}><summary>{name}{done}</summary>'
                   f'<a class="part" href="{prefix}docs/{d}/index.html"{" aria-current=page" if current == d else ""}>本部分概览</a>{items}</details>')
    out.append(a("docs/capstone.html", "毕业项目", "capstone", "top-link"))
    out.append(a("labs/index.html", "实验脚本", "labs", "top-link"))
    return "\n".join(out)

CSS = read("tools/site.css")
JS = read("tools/site.js")

def page(path, title, body, current, extra_class="", rail=""):
    prefix = "../" * path.count("/")
    doc = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} · {SITE_TITLE}</title>
<link rel="stylesheet" href="{prefix}assets/site.css">
</head><body class="{extra_class}" data-prefix="{prefix}">
<div class="readbar" aria-hidden="true"></div>
<header class="top"><button class="menu" type="button" aria-label="打开目录">☰</button>
<a class="brand" href="{prefix}index.html">{SITE_TITLE}</a>
<div class="search"><input id="q" type="search" placeholder="搜索讲义：RDMA、BGP、光模块…" autocomplete="off" aria-label="搜索"><div id="results" hidden></div></div>
<a class="gh" href="{REPO}">GitHub</a></header>
<div class="wrap"><nav class="side" aria-label="课程目录">{sidebar(prefix, current)}</nav>
<main class="content">{body}</main>{rail}</div>
<button class="totop" type="button" aria-label="回到顶部" hidden>↑</button>
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js"></script>
<script src="{prefix}assets/site.js"></script>
<script src="{prefix}assets/sims.js" defer></script>
</body></html>"""
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, "w", encoding="utf-8").write(doc)

def lecture_page(d, name, n):
    md = strip_footer(read(f"docs/{d}/lecture-{n:02d}.md"))
    html_ = md_to_html(md)
    for key, ns, t, intro in SIMS:
        if n in ns:
            block = f'<h3 id="sim-{key}">互动实验：{t}</h3>' + sim_block(key, t, intro + "先在这里看清机制，再做下面的动手实践。")
            m = re.search(r'<h3 id="[^"]+">动手实践</h3>', html_)
            html_ = html_[:m.start()] + block + html_[m.start():] if m else html_ + block
    body, toc = enhance_lecture(html_)
    h1_end = body.index("</h1>") + 5
    meta = (f'<div class="meta"><a href="index.html">{name}</a><span>第 {n} 讲 / 共 {TOTAL} 讲</span>'
            f'<span>阅读约 {minutes(md)} 分钟</span></div>')
    toc_html = "".join(f'<a href="#{i}">{re.sub("<.*?>", "", t)}</a>' for i, t in toc)
    inline_toc = f'<details class="toc-inline"><summary>本讲目录</summary>{toc_html}</details>' if toc else ""
    body = meta + body[:h1_end] + inline_toc + body[h1_end:]
    def card(k, label):
        if k not in LECT: return '<span></span>'
        dd = LECT[k][0]
        return (f'<a class="card {"prev" if k < n else "next"}" href="../{dd}/lecture-{k:02d}.html">'
                f'<small>{label}</small>第 {k} 讲 · {html.escape(LECT[k][3])}</a>')
    last = card(n + 1, "下一讲") if n < TOTAL else '<a class="card next" href="../capstone.html"><small>下一步</small>毕业项目</a>'
    body += (f'<div class="finish"><button class="done-btn" type="button" data-n="{n}">标记本讲已完成</button>'
             f'<span class="done-hint">进度只保存在你当前的浏览器里</span></div>'
             f'<nav class="pager">{card(n - 1, "上一讲")}{last}</nav>')
    rail = f'<aside class="rail"><div class="rail-in"><b>本讲目录</b>{toc_html}</div></aside>' if toc else ""
    page(f"docs/{d}/lecture-{n:02d}.html", LECT[n][2], body, n, "lecture", rail)
    return md

# ---------- 生成 ----------
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(os.path.join(OUT, "assets"))
open(os.path.join(OUT, "assets", "site.css"), "w", encoding="utf-8").write(CSS)
open(os.path.join(OUT, "assets", "site.js"), "w", encoding="utf-8").write(JS)
open(os.path.join(OUT, "assets", "sims.js"), "w", encoding="utf-8").write(read("tools/sims.js"))
open(os.path.join(OUT, ".nojekyll"), "w").write("")
index = []

for d, name, ns in PARTS:
    md = strip_footer(read(f"docs/{d}/README.md"))
    page(f"docs/{d}/index.html", name, md_to_html(md), d)
    for n in ns:
        md = lecture_page(d, name, n)
        index.append({"t": LECT[n][2], "u": f"docs/{d}/lecture-{n:02d}.html", "p": name, "x": text_of(md)})
for f, cur, t in (("guide", "guide", "学习指南与路线图"), ("capstone", "capstone", "毕业项目"), ("glossary", "glossary", "术语表")):
    md = strip_footer(read(f"docs/{f}.md"))
    page(f"docs/{f}.html", t, md_to_html(md), cur, f)
    index.append({"t": t, "u": f"docs/{f}.html", "p": "", "x": text_of(md)})

# 互动实验总览
parts_ = ['<h1>互动实验</h1><p>把讲义里最核心的几个机制做成了可以直接在网页上操作的实验：拖动滑块、点按钮，就能看到包怎么走、队列怎么涨、带宽怎么被浪费。手机上也能玩。每个实验也嵌在对应讲义的「动手实践」之前。</p>',
          '<div class="sim-index">' + "".join(f'<a href="#sim-{k}"><b>{t}</b><span>第 {"、".join(map(str, ns))} 讲</span></a>' for k, ns, t, _ in SIMS) + '</div>']
for key, ns, t, intro in SIMS:
    links = "、".join(f'<a href="../docs/{LECT[n][0]}/lecture-{n:02d}.html">第 {n} 讲</a>' for n in ns)
    parts_.append(f'<h2 id="sim-{key}">{t}</h2>' + sim_block(key, t, intro, f"　原理见{links}。"))
page("sims/index.html", "互动实验", "".join(parts_), "sims")
index.append({"t": "互动实验", "u": "sims/index.html", "p": "", "x": " ".join(t + " " + i for _, _, t, i in SIMS)})

# 实验脚本：每讲一页，直接展示源码
lab_dirs = sorted(x for x in os.listdir(os.path.join(ROOT, "labs")) if os.path.isdir(os.path.join(ROOT, "labs", x)))
n_files = 0
for d in lab_dirs:
    files = sorted(os.listdir(os.path.join(ROOT, "labs", d)))
    n_files += len(files)
    n = int(d[1:]) if d[1:].isdigit() else None
    head = (f'<div class="meta"><a href="../index.html">实验脚本</a></div><h1>第 {n} 讲的实验脚本</h1>'
            f'<p>讲义：<a href="../../docs/{LECT[n][0]}/lecture-{n:02d}.html">{html.escape(LECT[n][2])}</a></p>'
            if n else '<div class="meta"><a href="../index.html">实验脚本</a></div><h1>毕业项目计算器</h1><p>讲义：<a href="../../docs/capstone.html">毕业项目</a></p>')
    parts = [head, '<p class="files">' + " · ".join(f'<a href="#f-{i}">{html.escape(f)}</a>' for i, f in enumerate(files)) + "</p>"]
    for i, f in enumerate(files):
        src = open(os.path.join(ROOT, "labs", d, f), encoding="utf-8").read()
        parts.append(f'<h2 id="f-{i}">{html.escape(f)}</h2><p class="small"><a href="{REPO}/blob/main/labs/{d}/{f}">在 GitHub 查看或下载</a></p>'
                     f'<div class="code"><button class="copy" type="button">复制</button><pre><code>{html.escape(src)}</code></pre></div>')
    page(f"labs/{d}/index.html", f"实验脚本 {d}", "".join(parts), "labs")
page("labs/index.html", "实验脚本", md_to_html(strip_footer(read("labs/README.md"))), "labs")

# 首页
sys.path.insert(0, os.path.join(ROOT, "tools"))
from glossary_terms import TERMS
N_TERMS = len(TERMS)
readme = read("README.md")
readme = re.sub(r"\n> 在线阅读：[^\n]*\n", "\n", readme)   # 网站上不需要指向自己的说明
stats = (f'<div class="stats"><div><b>10</b><span>个部分</span></div><div><b>{TOTAL}</b><span>讲</span></div>'
         f'<div><b>{n_files}</b><span>个实验文件</span></div><div><b>{N_TERMS}</b><span>个术语</span></div></div>'
         f'<div class="progress-card" hidden><div class="pbar"><i></i></div><p class="ptext"></p></div>'
         f'<div class="start"><a class="btn" href="docs/part01-foundations/lecture-01.html">从第 1 讲开始</a>'
         f'<a class="btn ghost" href="sims/index.html">玩互动实验</a>'
         f'<a class="btn ghost" href="docs/guide.html">学习指南</a></div>')
home = md_to_html(readme).replace("</h1>", "</h1>" + stats, 1)
page("index.html", "首页", home, "home", "home")

lect_index = {n: {"t": LECT[n][3], "u": f"docs/{LECT[n][0]}/lecture-{n:02d}.html"} for n in LECT}
open(os.path.join(OUT, "search.json"), "w", encoding="utf-8").write(json.dumps(index, ensure_ascii=False))
open(os.path.join(OUT, "lectures.json"), "w", encoding="utf-8").write(json.dumps(lect_index, ensure_ascii=False))
print("生成文件：", sum(len(fs) for _, _, fs in os.walk(OUT)), "个 →", OUT)
