# 互联网是怎么「商业地」选路的：客户 / 对等 / 上游三种关系 + 两条规则，就决定了全球流量怎么走
# 规则 1（选路偏好）：从客户学到的路由 > 从对等方学到的 > 从上游学到的（客户付钱给我，走客户最赚钱）
# 规则 2（谁能看到）：从客户学到的路由告诉所有人；从对等方或上游学到的只告诉自己的客户（不白给别人当中转）
# 用法：python3 internet_policy.py
import math

REL = {  # (A, B): A 眼中的 B 是什么 —— customer / peer / provider
}
def link(a, b, kind):                       # kind: "c2p"（a 是 b 的客户）或 "p2p"（对等）
    if kind == "c2p": REL[(a, b)], REL[(b, a)] = "provider", "customer"
    else:             REL[(a, b)] = REL[(b, a)] = "peer"

# 拓扑：两家全球骨干（Tier 1）互为对等；两家地区运营商分别买它们的转接；
#       一家小 ISP 和一家内容公司（视频/AI 服务）在交换中心（IXP）和地区运营商 R1 免费互联
link("T1a", "T1b", "p2p")
link("R1", "T1a", "c2p"); link("R2", "T1b", "c2p"); link("R2", "T1a", "c2p")
link("小ISP", "R1", "c2p"); link("内容商", "T1b", "c2p"); link("内容商", "R1", "p2p")
ASES = sorted({a for a, _ in REL})
PREF = {"customer": 3, "peer": 2, "provider": 1}

def propagate(origin, leak=None):
    best = {origin: [origin]}                # 每个 AS 选中的 AS 路径
    learned_from = {origin: "self"}
    changed = True
    while changed:
        changed = False
        for a in ASES:
            if a not in best: continue
            for b in ASES:
                if (a, b) not in REL or b in best[a]: continue
                rel_src = learned_from[a]
                exportable = rel_src in ("self", "customer") or REL[(a, b)] == "customer" or (leak == a)
                if not exportable: continue
                cand, how = [b] + best[a], REL[(b, a)]
                cur = best.get(b)
                better = cur is None or (PREF[how], -len(cand)) > (PREF[learned_from[b]], -len(cur))
                if better:
                    best[b], learned_from[b] = cand, how; changed = True
    return best, learned_from

for title, leak in (("正常情况", None), ("路由泄露：R2 把从上游 T1b 学到的路由，违规告诉了另一个上游 T1a", "R2")):
    print(f"\n【{title}】目的地：内容商的服务器")
    best, how = propagate("内容商", leak)
    for a in ASES:
        if a == "内容商": continue
        path = " → ".join(best[a]) if a in best else "（不可达）"
        print(f"  {a:6} 走 {path:32} 来自{dict(customer='客户', peer='对等方', provider='上游').get(how.get(a), '')}")

# ---- 家庭宽带 PON：一根光纤经无源分光器分给几十户，分光本身就是巨大的光损耗 ----
print("\nPON 分光损耗（理想值 10·log10(N)，实际器件再多约 1–3 dB）；带宽按所有用户同时满载平均分：")
for n in (8, 16, 32, 64, 128):
    print(f"  1:{n:<4} 理想 {10 * math.log10(n):4.1f} dB；每户在下行方向平均分到 {2.5 / n * 1000:6.1f} Mb/s"
          f"（GPON 下行 2.5 Gb/s）/ {10 / n * 1000:6.1f} Mb/s（XGS-PON 10 Gb/s）")
