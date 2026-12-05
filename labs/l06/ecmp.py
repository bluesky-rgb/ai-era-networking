import random
from collections import Counter

PATHS = 8      # 等价路径数（例如 8 台 Spine）
FLOWS = 8      # 同时在跑的大流数量
TRIALS = 10000 # 模拟次数

def one_trial():
    # ECMP：每条流按哈希固定走一条路径，这里用随机数模拟哈希结果
    load = Counter(random.randrange(PATHS) for _ in range(FLOWS))
    busiest = max(load.values())
    ideal = FLOWS / PATHS              # 完全均匀时每条路径的流数
    return busiest, ideal / busiest    # 有效带宽 = 理想 / 最忙链路

stats = Counter()
eff_sum = 0
for _ in range(TRIALS):
    busiest, eff = one_trial()
    stats[busiest] += 1
    eff_sum += eff

print(f"{FLOWS} 条流分到 {PATHS} 条路径：")
for k in sorted(stats):
    print(f"  最忙路径挤了 {k} 条流的概率：{stats[k] / TRIALS:.1%}")
print(f"平均有效带宽：理想值的 {eff_sum / TRIALS:.0%}")
print("按包喷洒（每条流均分到所有路径）：理想值的 100%")
