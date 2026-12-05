# 网络自动化流水线：YAML 意图 → 生成配置 → 变更前校验 → 与线上配置对比 → 模拟验证全网可达
# 用法：python3 netauto.py <意图.yaml> [--stable] [--force]     （需要 PyYAML 和 Jinja2）
#   --stable  按「第几台 leaf × 第几台 spine」固定分配互联地址；不加则按顺序依次分配
#   --force   即使变更会中断已有 BGP 会话也照样写出配置
import collections, difflib, ipaddress, os, sys
import jinja2, yaml

intent = yaml.safe_load(open(sys.argv[1]))
STABLE, FORCE, out_dir = "--stable" in sys.argv, "--force" in sys.argv, "configs"
spines, leaves = intent["spines"], intent["leaves"]
devices = {d["name"]: dict(d, links=[], servers=d.get("servers")) for d in spines + leaves}

# ---- 1. 地址分配：确定性地从地址池里切，同样的输入永远得到同样的配置 ----
p2p = list(ipaddress.ip_network(intent["fabric"]["p2p_pool"]).subnets(new_prefix=31))
loop_pool = list(ipaddress.ip_network(intent["fabric"]["loopback_pool"]).hosts())
for i, s in enumerate(spines):                           # 环回地址：spine 用 .1 起，leaf 用 .11 起，互不挤占
    devices[s["name"]]["loopback"] = str(loop_pool[i])
for j, l in enumerate(leaves):
    devices[l["name"]]["loopback"] = str(loop_pool[10 + j])
seq = iter(p2p)
for si, s in enumerate(spines):                          # Spine-Leaf：每台 leaf 连每台 spine
    for li, l in enumerate(leaves):
        # 顺序分配：链路编号取决于「前面已经有多少条链路」——中间插一台设备，后面全部挪位
        # 固定分配：链路编号只取决于这对设备自己的位置（每台 leaf 预留 8 个 spine 名额）
        a, b = list(p2p[li * 8 + si] if STABLE else next(seq))
        sd, ld = devices[s["name"]], devices[l["name"]]
        sd["links"].append(dict(peer=l["name"], ifname=f"eth-{l['name']}", local_ip=str(a), peer_ip=str(b), peer_asn=l["asn"]))
        ld["links"].append(dict(peer=s["name"], ifname=f"eth-{s['name']}", local_ip=str(b), peer_ip=str(a), peer_asn=s["asn"]))

# ---- 2. 变更前校验：在碰任何设备之前把错误挡下来 ----
errors = []
leaf_asns = collections.Counter(l["asn"] for l in leaves)
errors += [f"leaf 的 AS 号 {a} 重复使用了 {n} 次（eBGP 会因为 AS 路径环路检测而丢掉彼此的路由）"
           for a, n in leaf_asns.items() if n > 1]
nets = [(l["name"], ipaddress.ip_network(l["servers"])) for l in leaves]
nets += [("p2p_pool", ipaddress.ip_network(intent["fabric"]["p2p_pool"])),
         ("loopback_pool", ipaddress.ip_network(intent["fabric"]["loopback_pool"]))]
for i, (n1, a) in enumerate(nets):
    for n2, b in nets[i + 1:]:
        if a.overlaps(b):
            errors.append(f"{n1} 的 {a} 和 {n2} 的 {b} 地址重叠")
if errors:
    print("校验失败，未生成任何配置：\n  " + "\n  ".join(errors)); sys.exit(1)
print(f"校验通过：{len(spines)} 台 spine、{len(leaves)} 台 leaf、{len(spines) * len(leaves)} 条链路")

# ---- 3. 生成配置，与上一版（视为线上配置）逐行对比，评估「爆炸半径」----
tpl = jinja2.Environment(loader=jinja2.FileSystemLoader("."), trim_blocks=True, lstrip_blocks=True).get_template("bgp.j2")
os.makedirs(out_dir, exist_ok=True)
rendered, disruptive = {}, 0
for name, d in devices.items():
    new, path = tpl.render(d=d), os.path.join(out_dir, f"{name}.conf")
    old = open(path).read() if os.path.exists(path) else ""
    diff = [l for l in difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0)
            if l[:1] in "+-" and l[:3] not in ("+++", "---")]
    removed = [l for l in diff if l.startswith(("- neighbor", "- ip address"))]   # 删掉了在用的地址或邻居
    disruptive += len(removed)
    if diff:
        if not old:
            print(f"  {name}：新设备")
        else:
            print(f"  {name}：新增 {sum(l[0] == '+' for l in diff)} 行，删除 {sum(l[0] == '-' for l in diff)} 行"
                  + (f"，其中 {len(removed)} 行会中断已有的地址或 BGP 邻居" if removed else ""))
    rendered[path] = new
if disruptive and not FORCE:
    print(f"\n已拒绝写入：这次变更会改动 {disruptive} 处已在使用的地址或邻居，相关 BGP 会话会中断。"
          "\n确认这是有意为之，再加 --force 重新运行。"); sys.exit(2)
for path, text in rendered.items():
    open(path, "w").write(text)

# ---- 4. 部署后验证（这里在生成的配置上模拟）：任意两台 leaf 之间有几条等价路径？ ----
neighbors = collections.defaultdict(set)
for name, d in devices.items():
    for l in d["links"]:
        neighbors[name].add(l["peer"])
bad = []
for a in leaves:
    for b in leaves:
        if a is b: continue
        paths = [s for s in neighbors[a["name"]] if b["name"] in neighbors[s]]   # leaf → spine → leaf
        if len(paths) < len(spines):
            bad.append(f"{a['name']} → {b['name']} 只有 {len(paths)} 条路径")
print("\n验证：" + ("任意两台 leaf 之间都有 %d 条等价路径（ECMP）" % len(spines) if not bad else "\n  ".join(bad)))
