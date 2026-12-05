# 第 48 讲：网络自动化与配置即代码

**实践目标：用一个 YAML 文件描述一套 Spine-Leaf 网络的「意图」，写一条流水线自动完成：分配地址 → 生成每台设备的 BGP 配置 → 变更前校验 → 与线上配置对比并评估影响范围 → 验证全网路径。然后亲手踩一个自动化里最常见的坑：只加了一台交换机，生成器却把 24 处已在用的地址全改了——再让流水线把这种变更挡下来，并改用稳定的分配方式。**

**核心问题：一千台交换机，手工登录逐台敲命令，一定会出错。把配置交给程序生成，错误就消失了吗？** 不会——程序会把一个错误一次性复制到所有设备上。自动化真正的价值不在「快」，而在「每次变更都经过同样的校验、对比和验证」。

### 使用场景

- **数据中心和 AI 集群建网**：几百上千台交换机的地址、AS 号、BGP 邻居全部从一份意图文件生成，新增一个机柜只改几行 YAML
- **日常变更**：加一台服务器网段、调整一条策略，先在代码评审里看 diff，再由流水线下发——和改代码走一样的流程（Git、评审、测试、上线、回滚）
- **合规与审计**：所有配置都在 Git 里，谁在什么时候改了什么一目了然；还能定期把线上配置拉回来和 Git 对比，发现有人手工改过（配置漂移）
- **故障自愈**：监控发现链路异常，自动把流量从这条链路上移走（调大 BGP 路径代价或下线），再通知人工处理

### 交互流程

一条典型的网络变更流水线：

1. **意图（source of truth）**：人只维护高层描述——有哪些设备、各自的角色和 AS 号、服务器网段。不写任何具体的 IP 地址和命令
2. **生成**：程序按固定规则分配地址，把意图套进模板（Jinja2 是最常用的模板引擎）生成每台设备的完整配置
3. **变更前校验**：在碰任何设备之前检查——AS 号有没有冲突、地址有没有重叠、拓扑是否满足设计（每台 leaf 都连了每台 spine）
4. **对比与影响评估**：生成的新配置和线上配置逐行对比。只增加内容通常是安全的；修改或删除正在使用的地址、邻居会中断业务，需要更高级别的审批
5. **下发**：通过 SSH / NETCONF / gNMI 或设备 API 推送。大规模网络会**分批（金丝雀）**：先改一台，观察几分钟，没问题再改下一批
6. **部署后验证**：检查 BGP 会话是否都建立、路由条数是否符合预期、关键路径是否可达（第 23 讲的排障方法变成自动化检查）。不通过就**自动回滚**到上一版配置

### 关键机制

**设备的几种「可编程接口」**

| 方式 | 怎么交互 | 特点 |
| --- | --- | --- |
| SSH + 命令行 | 程序模拟人敲命令，解析屏幕输出 | 什么设备都支持，但输出格式随版本变化，解析脆弱 |
| NETCONF / YANG | 通过 SSH 传结构化的 XML 配置，YANG 定义数据模型 | 支持事务：整批配置要么全部生效要么全部不生效；可先校验再提交 |
| gNMI / gRPC | 基于 HTTP/2（第 37 讲）的 gRPC，传 Protocol Buffers | 既能下发配置，也能订阅实时遥测数据流，取代老旧的 SNMP 轮询 |
| REST API / 控制器 | 设备或控制器提供 HTTP 接口 | 最容易上手；SDN 控制器（第 47 讲）通常这样对外 |

- **幂等与确定性**：同样的输入，每次生成的配置必须一字不差。否则每次运行都会产生「虚假 diff」，真正的变更就淹没在噪音里了
- **稳定分配**：本讲会亲眼看到，「按顺序给链路分配地址」看似合理，却会在中间插入一台设备时让后面所有链路的地址全部挪位。好的做法是让每个资源的分配只取决于它自身的标识（第几台 leaf × 第几台 spine），或者把已分配的结果记录下来，以后只增不改
- **影响范围（爆炸半径）**：自动化让「改一台」和「改一千台」一样容易，也让一个错误同样容易扩散。所以流水线里必须有「变更会影响多少已在使用的东西」这一关，并配合分批下发
- **声明式 vs 命令式**：命令式是「执行这几条命令」，声明式是「最终应该是这个样子」，由工具算出要执行什么。网络自动化越来越偏向声明式——K8s、Terraform、NETCONF 的整体替换都是这个思路
- **AI 时代的变化**：越来越多团队让大模型帮忙写配置和变更脚本，但上面的校验、对比、分批、验证一个都不能少——它们正好是检查模型输出的护栏

### 动手实践

需要 PyYAML 和 Jinja2（`pip install pyyaml jinja2`）。三个文件放在同一个目录里。

**第一步：写意图**。存为 `fabric.yaml`：

```yaml
# 唯一的「真相来源」：要改网络，只改这个文件，其余全部由程序生成
fabric:
  p2p_pool: 10.255.0.0/24      # 交换机之间互联地址从这里自动分配，每条链路一个 /31
  loopback_pool: 10.0.0.0/24   # 每台设备的环回地址（路由器 ID）
spines:
  - {name: spine1, asn: 65000}
  - {name: spine2, asn: 65000}
leaves:
  - {name: leaf1, asn: 65101, servers: 10.1.1.0/24}
  - {name: leaf2, asn: 65102, servers: 10.1.2.0/24}
  - {name: leaf3, asn: 65103, servers: 10.1.3.0/24}
  - {name: leaf4, asn: 65104, servers: 10.1.4.0/24}
```

这是数据中心常见的设计：所有 spine 共用一个 AS，每台 leaf 一个独立 AS，leaf 和每台 spine 建立 eBGP，靠 ECMP 在多台 spine 之间分担流量（第 5、6 讲）。

**第二步：写模板**。存为 `bgp.j2`（FRR 的配置格式）：

```text
! 由 netauto.py 根据 fabric.yaml 生成，请勿手工修改
hostname {{ d.name }}
!
interface lo
 ip address {{ d.loopback }}/32
{% for l in d.links %}
interface {{ l.ifname }}
 description to-{{ l.peer }}
 ip address {{ l.local_ip }}/31
{% endfor %}
!
router bgp {{ d.asn }}
 bgp router-id {{ d.loopback }}
 bgp bestpath as-path multipath-relax
{% for l in d.links %}
 neighbor {{ l.peer_ip }} remote-as {{ l.peer_asn }}
 neighbor {{ l.peer_ip }} description {{ l.peer }}
{% endfor %}
 address-family ipv4 unicast
  network {{ d.loopback }}/32
{% if d.servers %}
  network {{ d.servers }}
{% endif %}
  maximum-paths 8
 exit-address-family
!
```

**第三步：写流水线**。存为 `netauto.py`：

```python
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
```

**第四步：跑五个场景**

```bash
# 准备两份变体：一份把 leaf2 的 AS 号写错成和 leaf1 相同，一份在末尾加一台 leaf5
sed 's/name: leaf2, asn: 65102/name: leaf2, asn: 65101/' fabric.yaml > fabric-bad.yaml
sed 's|  - {name: leaf4, asn: 65104, servers: 10.1.4.0/24}|&\n  - {name: leaf5, asn: 65105, servers: 10.1.5.0/24}|' fabric.yaml > fabric-add-leaf5.yaml

python3 netauto.py fabric-bad.yaml                    # ① 写错的意图
python3 netauto.py fabric.yaml                        # ② 顺序分配，首次生成
python3 netauto.py fabric-add-leaf5.yaml              # ③ 顺序分配，加一台 leaf5
rm -rf configs
python3 netauto.py fabric.yaml --stable               # ④ 固定分配，首次生成
python3 netauto.py fabric-add-leaf5.yaml --stable     # ⑤ 固定分配，加一台 leaf5
cat configs/leaf5.conf
```

我在本机实测的输出（节选）：

```text
① 校验失败，未生成任何配置：
  leaf 的 AS 号 65101 重复使用了 2 次（eBGP 会因为 AS 路径环路检测而丢掉彼此的路由）

③ 校验通过：2 台 spine、5 台 leaf、10 条链路
  spine1：新增 5 行，删除 0 行
  spine2：新增 17 行，删除 12 行，其中 12 行会中断已有的地址或 BGP 邻居
  leaf1：新增 3 行，删除 3 行，其中 3 行会中断已有的地址或 BGP 邻居
  leaf2：新增 3 行，删除 3 行，其中 3 行会中断已有的地址或 BGP 邻居
  leaf3：新增 3 行，删除 3 行，其中 3 行会中断已有的地址或 BGP 邻居
  leaf4：新增 3 行，删除 3 行，其中 3 行会中断已有的地址或 BGP 邻居
  leaf5：新设备
已拒绝写入：这次变更会改动 24 处已在使用的地址或邻居，相关 BGP 会话会中断。

⑤ 校验通过：2 台 spine、5 台 leaf、10 条链路
  spine1：新增 5 行，删除 0 行
  spine2：新增 5 行，删除 0 行
  leaf5：新设备
验证：任意两台 leaf 之间都有 2 条等价路径（ECMP）
```

读法：

- **场景 ①**：一个手误在生成配置之前就被拦下。如果没有这一关，leaf1 和 leaf2 会因为 AS 号相同而互相丢弃对方的路由（eBGP 看到自己的 AS 号出现在路径里，会当成环路），两个机柜的服务器彼此不通，而所有 BGP 会话都显示「正常」——这类故障很难查
- **场景 ③ 是本讲最重要的一课**：只是在末尾加了一台 leaf，「顺序分配」却让 spine2 的全部 4 条已有链路和 4 台老 leaf 的地址都挪了位置。真下发下去，spine2 的所有 BGP 会话都会断开重建，整个网络一半的容量瞬间消失。生成器本身没有任何「bug」，它只是忠实地执行了一个不稳定的规则
- **场景 ⑤**：换成固定分配，同样是加一台 leaf，变更只有新增、没有任何删除，可以放心下发

**第五步：把配置真正下发到设备**（思路示例，需要第 20 讲那样的 FRR 容器环境，且接口名要和容器里的真实网卡对应；未在本机实测）

```bash
# 逐台下发：备份 → 应用 → 等待 → 检查 BGP 会话 → 不达标就回滚并停止，后面的设备不再继续
for dev in leaf5 spine1 spine2; do
  docker exec $dev vtysh -c "show running-config" > backup-$dev.conf
  docker cp configs/$dev.conf $dev:/tmp/new.conf
  docker exec $dev /usr/lib/frr/frr-reload.py --reload /tmp/new.conf    # 只执行差异部分
  sleep 15
  up=$(docker exec $dev vtysh -c "show bgp summary json" | python3 -c \
    'import json,sys; p=json.load(sys.stdin)["ipv4Unicast"]["peers"]; print(sum(v["state"]=="Established" for v in p.values()), len(p))')
  set -- $up
  if [ "$1" != "$2" ]; then
    echo "$dev：只有 $1/$2 个 BGP 会话建立，回滚"
    docker cp backup-$dev.conf $dev:/tmp/old.conf
    docker exec $dev /usr/lib/frr/frr-reload.py --reload /tmp/old.conf
    exit 1
  fi
  echo "$dev：$1/$2 个 BGP 会话正常"
done
```

注意下发顺序：先配新设备 leaf5，再配 spine——这样 spine 上新增的邻居一配上就能立即建立会话，而不是先挂一个「对端还不存在」的邻居。

**完成标准**

- [ ] 五个场景的输出和上面一致，能逐条解释
- [ ] 能说清楚为什么场景 ③ 的生成器「没有 bug」却会造成严重故障，以及固定分配为什么能避免
- [ ] 给 `netauto.py` 再加一条校验，例如「每台 leaf 的服务器网段必须落在 10.1.0.0/16 之内」，并用一个写错的 YAML 证明它会生效

### 自测题

1. 同事说：「反正配置都是程序生成的，不用再看 diff 了。」你怎么回应？
2. 用「固定分配」时，如果以后某个机柜要接第 9 台 spine，会发生什么？应该怎样提前设计？
3. 有人手工登录交换机改了一条配置，下一次流水线运行时会发生什么？这是好事还是坏事？

**参考答案**

1. 程序只保证「按规则生成」，不保证规则和输入是对的。场景 ③ 就是规则没错、输入也没错，结果却会中断一半网络。diff 和影响评估是唯一能在下发前看到真实后果的地方。
2. 每台 leaf 只预留了 8 个 spine 名额，第 9 台会和下一台 leaf 的地址冲突。设计时要按网络可能的最大规模预留（例如 16 或 32），或者把已分配的结果持久化到一个地址管理系统（IPAM）里，新资源只从空闲地址里拿。
3. 生成的配置会和线上配置产生 diff，流水线会把手工改动覆盖掉（或者被影响评估拦下）。这既是好事——防止配置漂移、保证 Git 里的才是真相；也提醒团队：紧急情况下的手工修改，事后必须补回意图文件，否则下一次自动化运行会把它「修」回去。

---

[← 第 47 讲](lecture-47.md) · [第九部分：安全攻防、内核与可编程网络](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l48/) · [第 49 讲 →](../part10-hardware-internet/lecture-49.md)
