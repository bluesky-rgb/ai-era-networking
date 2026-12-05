# 测量流式响应的：首字延迟（TTFT）、平均每字间隔、总时间
import sys, time, urllib.request

url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
start = time.perf_counter()
times = []
with urllib.request.urlopen(url) as resp:
    for line in resp:
        line = line.decode().strip()
        if line.startswith("data: ") and line != "data: [DONE]":
            times.append(time.perf_counter() - start)
            print(line[6:], end="", flush=True)
total = time.perf_counter() - start
gaps = [b - a for a, b in zip(times, times[1:])]
print(f"\n首字延迟 TTFT：{times[0] * 1000:.0f} ms")
print(f"平均每字间隔：{sum(gaps) / len(gaps) * 1000:.0f} ms")
print(f"总时间：{total * 1000:.0f} ms，共 {len(times)} 个字")
