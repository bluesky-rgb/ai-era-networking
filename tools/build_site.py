#!/usr/bin/env python3
"""把仓库里的讲义和实验脚本生成一个静态网站（输出到 _site/），用于 GitHub Pages。
用法：pip install markdown && python3 tools/build_site.py
"""
import html, json, os, re, shutil, glob
import markdown

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "_site")
SITE_TITLE = "AI 时代网络学习系列"
REPO = "https://github.com/bluesky-rgb/ai-era-networking"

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

LECT = {}   # n -> (part_dir, title)
for d, _, ns in PARTS:
    for n in ns:
        LECT[n] = (d, title_of(read(f"docs/{d}/lecture-{n:02d}.md")))

def md_to_html(md):
    body = markdown.markdown(md, extensions=["tables", "fenced_code", "toc", "sane_lists"],
                             extension_configs={"toc": {"slugify": lambda v, s: "h-" + str(abs(hash(v)) % 10**8)}})
    body = re.sub(r'<pre><code class="language-mermaid">(.*?)</code></pre>',
                  lambda m: f'<pre class="mermaid">{m.group(1)}</pre>', body, flags=re.S)
    body = body.replace("<li>[ ] ", '<li class="task"><input type="checkbox" disabled> ')
    body = body.replace("<li>[x] ", '<li class="task"><input type="checkbox" checked disabled> ')
    body = re.sub(r'<pre><code class="language-(\w+)">', r'<div class="code"><button class="copy" type="button">复制</button><pre><code class="language-\1">', body)
    body = re.sub(r'<pre><code>', r'<div class="code"><button class="copy" type="button">复制</button><pre><code>', body)
    body = body.replace("</code></pre>", "</code></pre></div>")
    body = body.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
    # .md 链接 → .html；README → index
    def fix(m):
        href = m.group(1)
        if href.startswith(("http", "#", "mailto")): return m.group(0)
        href = re.sub(r"README\.md(#|$)", r"index.html\1", href)
        href = re.sub(r"\.md(#|$)", r".html\1", href)
        if href.endswith("/"): href += "index.html"
        return f'href="{href}"'
    return re.sub(r'href="([^"]+)"', fix, body)

def text_of(md):
    t = re.sub(r"```.*?```", " ", md, flags=re.S)
    t = re.sub(r"[#*`|>\[\]()_-]+", " ", t)
    return re.sub(r"\s+", " ", t)

def sidebar(prefix, current):
    out = [f'<a class="home" href="{prefix}index.html">首页与主线</a>',
           f'<a href="{prefix}docs/guide.html"{" aria-current=page" if current=="guide" else ""}>学习指南与路线图</a>']
    for d, name, ns in PARTS:
        open_ = " open" if any(current == n for n in ns) or current == d else ""
        items = "".join(f'<a href="{prefix}docs/{d}/lecture-{n:02d}.html"{" aria-current=page" if current==n else ""}>'
                        f'<span class="n">{n}</span>{html.escape(LECT[n][1].split("：",1)[-1])}</a>' for n in ns)
        out.append(f'<details{open_}><summary>{name}</summary><a class="part" href="{prefix}docs/{d}/index.html">本部分概览</a>{items}</details>')
    out.append(f'<a href="{prefix}docs/capstone.html"{" aria-current=page" if current=="capstone" else ""}>毕业项目</a>')
    out.append(f'<a href="{prefix}labs/index.html"{" aria-current=page" if current=="labs" else ""}>实验脚本</a>')
    return "\n".join(out)

CSS = open(os.path.join(ROOT, "tools", "site.css"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "tools", "site.js"), encoding="utf-8").read()

def page(path, title, body, current, extra_class=""):
    depth = path.count("/")
    prefix = "../" * depth
    doc = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} · {SITE_TITLE}</title>
<link rel="stylesheet" href="{prefix}assets/site.css">
</head><body class="{extra_class}" data-prefix="{prefix}">
<header class="top"><button class="menu" type="button" aria-label="打开目录">目录</button>
<a class="brand" href="{prefix}index.html">{SITE_TITLE}</a>
<div class="search"><input id="q" type="search" placeholder="搜索全部讲义，例如 RDMA、BGP、光模块" autocomplete="off"><div id="results" hidden></div></div>
<a class="gh" href="{REPO}">GitHub</a></header>
<div class="wrap"><nav class="side" aria-label="课程目录">{sidebar(prefix, current)}</nav>
<main class="content">{body}</main></div>
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js"></script>
<script src="{prefix}assets/site.js"></script>
</body></html>"""
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, "w", encoding="utf-8").write(doc)

shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(os.path.join(OUT, "assets"))
open(os.path.join(OUT, "assets", "site.css"), "w").write(CSS)
open(os.path.join(OUT, "assets", "site.js"), "w").write(JS)
open(os.path.join(OUT, ".nojekyll"), "w").write("")
index = []

# 讲义
for d, name, ns in PARTS:
    md = read(f"docs/{d}/README.md")
    page(f"docs/{d}/index.html", name, md_to_html(md), d)
    for n in ns:
        md = read(f"docs/{d}/lecture-{n:02d}.md")
        page(f"docs/{d}/lecture-{n:02d}.html", LECT[n][1], md_to_html(md), n)
        index.append({"t": LECT[n][1], "u": f"docs/{d}/lecture-{n:02d}.html", "p": name, "x": text_of(md)})
for f, cur, t in (("guide", "guide", "学习指南与路线图"), ("capstone", "capstone", "毕业项目")):
    md = read(f"docs/{f}.md")
    page(f"docs/{f}.html", t, md_to_html(md), cur)
    index.append({"t": t, "u": f"docs/{f}.html", "p": "", "x": text_of(md)})

# 实验脚本：每讲一页，直接展示源码
lab_dirs = sorted(d for d in os.listdir(os.path.join(ROOT, "labs")) if os.path.isdir(os.path.join(ROOT, "labs", d)))
for d in lab_dirs:
    files = sorted(os.listdir(os.path.join(ROOT, "labs", d)))
    n = int(d[1:]) if d[1:].isdigit() else None
    head = (f'<h1>第 {n} 讲的实验脚本</h1><p>讲义：<a href="../../docs/{LECT[n][0]}/lecture-{n:02d}.html">{html.escape(LECT[n][1])}</a></p>'
            if n else '<h1>毕业项目计算器</h1><p>讲义：<a href="../../docs/capstone.html">毕业项目</a></p>')
    parts = [head, '<p class="files">' + " · ".join(f'<a href="#{html.escape(f)}">{html.escape(f)}</a>' for f in files) + "</p>"]
    for f in files:
        src = open(os.path.join(ROOT, "labs", d, f), encoding="utf-8").read()
        parts.append(f'<h2 id="{html.escape(f)}">{html.escape(f)}</h2><p><a href="{REPO}/blob/main/labs/{d}/{f}">在 GitHub 查看或下载</a></p>'
                     f'<div class="code"><button class="copy" type="button">复制</button><pre><code>{html.escape(src)}</code></pre></div>')
    page(f"labs/{d}/index.html", f"实验脚本 {d}", "".join(parts), "labs")
page("labs/index.html", "实验脚本", md_to_html(read("labs/README.md")), "labs")

# 首页：README 正文 + 统计
readme = read("README.md")
stats = (f'<div class="stats"><div><b>10</b><span>个部分</span></div><div><b>55</b><span>讲</span></div>'
         f'<div><b>{sum(len(os.listdir(os.path.join(ROOT,"labs",d))) for d in lab_dirs)}</b><span>个实验脚本</span></div>'
         f'<div><b>1</b><span>个毕业项目</span></div></div>')
home = md_to_html(readme)
home = home.replace("</h1>", "</h1>" + stats, 1)
page("index.html", "首页", home, "home", "home")

open(os.path.join(OUT, "search.json"), "w", encoding="utf-8").write(json.dumps(index, ensure_ascii=False))
print("生成页面：", sum(len(fs) for _, _, fs in os.walk(OUT)), "个文件 →", OUT)
