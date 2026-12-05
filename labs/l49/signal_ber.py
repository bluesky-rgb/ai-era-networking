# NRZ 与 PAM4 的误码率对比，以及 FEC 怎么把误码「吃掉」
# 同样的最大电压摆幅：NRZ 一个符号 2 个电平（1 比特），PAM4 一个符号 4 个电平（2 比特），电平间距只剩 1/3
# 用法：python3 signal_ber.py           （纯 Python，约需十几秒）
import math, random

random.seed(1)
GRAY = {(0, 0): -1.0, (0, 1): -1 / 3, (1, 1): 1 / 3, (1, 0): 1.0}   # 格雷码：相邻电平只差 1 比特，看错一格只错 1 位
INV = {v: k for k, v in GRAY.items()}

def nrz(bits, sigma):
    return [1 if (1.0 if b else -1.0) + random.gauss(0, sigma) > 0 else 0 for b in bits]

def pam4(bits, sigma):
    out = []
    for i in range(0, len(bits), 2):
        v = GRAY[(bits[i], bits[i + 1])] + random.gauss(0, sigma)
        level = min(GRAY.values(), key=lambda L: abs(L - v))           # 判决：离哪个电平最近就认为是哪个
        out += INV[level]
    return out

def ber(a, b): return sum(x != y for x, y in zip(a, b)) / len(a)

N = 200_000
bits = [random.getrandbits(1) for _ in range(N)]
print("噪声强度σ   信噪比(dB)   NRZ 误码率     PAM4 误码率")
for sigma in (0.10, 0.15, 0.20, 0.25, 0.30, 0.40):
    snr = 20 * math.log10(1 / sigma)
    print(f"  {sigma:.2f}       {snr:5.1f}      {ber(bits, nrz(bits, sigma)):.2e}      {ber(bits, pam4(bits, sigma)):.2e}")

# ---- FEC：汉明码(7,4)，每 4 个数据位加 3 个校验位，能纠正任意 1 位错 ----
def h74_encode(d):
    d1, d2, d3, d4 = d
    return [d1 ^ d2 ^ d4, d1 ^ d3 ^ d4, d1, d2 ^ d3 ^ d4, d2, d3, d4]   # 位置 1,2,4 是校验位
def h74_decode(c):
    c = c[:]
    s = (c[0] ^ c[2] ^ c[4] ^ c[6]) | (c[1] ^ c[2] ^ c[5] ^ c[6]) << 1 | (c[3] ^ c[4] ^ c[5] ^ c[6]) << 2
    if s: c[s - 1] ^= 1                                                # 校验结果直接指出错在第几位
    return [c[2], c[4], c[5], c[6]]

data = bits[:100_000]
coded = [b for i in range(0, len(data), 4) for b in h74_encode(data[i:i + 4])]   # 100000 位 → 175000 位
print()
for sigma in (0.10, 0.15):
    rx = pam4(coded, sigma)
    decoded = [b for i in range(0, len(coded), 7) for b in h74_decode(rx[i:i + 7])]
    print(f"PAM4、σ={sigma}：线路误码率 {ber(coded, rx):.2e} → 汉明码纠错后 {ber(data, decoded):.2e}"
          f"（代价：多发 {7 / 4 - 1:.0%} 的比特）")

# ---- 线路编码与 FEC 的开销：标称速率和真正跑在线上的速率不一样 ----
print("\n标准                 每条通道波特率     调制    编码 / FEC               每通道净速率")
for name, gbd, bps, note, net in (
        ("10GBASE-R",          10.3125, 1, "64b/66b",                  10),
        ("25GBASE-R",          25.78125, 1, "64b/66b（可选 RS-FEC）",   25),
        ("100GBASE-DR/400G-DR4", 53.125, 2, "256b/257b + RS(544,514)", 100)):
    print(f"  {name:22} {gbd:>8} GBd    {'NRZ ' if bps == 1 else 'PAM4'}    {note:24} {net} Gb/s"
          f"（线上 {gbd * bps:.2f} Gb/s，开销 {gbd * bps / net - 1:.1%}）")
