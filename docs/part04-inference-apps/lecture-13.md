# 第 13 讲：推理服务、边缘与 CDN

**实践目标：自己搭一个「模拟大模型」流式服务，写脚本测出首字延迟和每字间隔；再用同样的方法测一个真实的 AI 服务，估算延迟里有多少是网络造成的。**

**核心问题：用户问一句话，延迟花在哪里？** 大致分三块：网络（建连和传输）、排队、模型计算（读懂输入 + 逐字生成）。

### 核心概念

**推理的两个阶段**：

- **Prefill（预填充）**：一次性处理整段输入，算力密集，决定**首字延迟（TTFT）**
- **Decode（解码）**：一个 token 一个 token 地生成，受显存带宽限制，决定**每字间隔**

**用户看到的首字延迟 ≈ 建连（2–3 个 RTT，见第 4 讲）+ 请求传输 + 排队 + Prefill**。跨大洲的 RTT 常在 100–200 毫秒，新建连接就可能花掉半秒，和模型本身的时间相当。

**推理系统里的网络**：

| 位置 | 做什么 | 关键指标 |
| --- | --- | --- |
| 边缘节点 / CDN | 在离用户近的地方结束 TLS、缓存静态内容、把请求引到合适的区域 | 缩短建连的 RTT |
| 负载均衡 / 路由层 | 把请求分配到不同的模型副本；相同前缀的请求尽量发到同一副本，复用已有的 KV 缓存 | 排队时间、缓存命中率 |
| 集群内部 | 大模型跨多卡多机部署；Prefill 与 Decode 分开部署时，要把 KV 缓存通过 RDMA 从一组机器传到另一组 | 带宽、尾延迟 |

### 类比：餐厅上菜

顾客走到餐厅（建连）、等位子（排队）、厨师备料（Prefill）、一道一道上菜（Decode）。开分店（边缘节点）让顾客少走路；先上第一道菜（流式输出）让顾客觉得不用等。

### 和 AI 的关系

- 训练看吞吐，推理更看延迟；推理流量已在快速增长，网络设计也在从「为训练优化」转向「两者兼顾」
- Agent 场景里一个任务要连续调用模型和工具几十次，每次的网络延迟会累加，这是第 14 讲的主题

### 动手实践

**第一步：启动模拟服务**。存为 `mock_llm.py`，运行 `python3 mock_llm.py`。

```python
# 一个假的「大模型」流式服务：先模拟 prefill 思考，再一个字一个字吐出来
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PREFILL = 0.30   # 模拟处理输入的时间（秒），决定首字延迟
PER_TOKEN = 0.05 # 模拟每生成一个字的时间（秒）
ANSWER = "网络是AI集群的血管，带宽和延迟决定了算力能发挥多少。"

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.end_headers()
        time.sleep(PREFILL)
        for ch in ANSWER:
            self.wfile.write(f"data: {ch}\n\n".encode())
            self.wfile.flush()
            time.sleep(PER_TOKEN)
        self.wfile.write(b"data: [DONE]\n\n")

    def log_message(self, *args):
        pass

print("模拟服务已启动：http://127.0.0.1:8000")
ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
```

**第二步：测量**。另开一个终端，存为 `measure.py`，运行 `python3 measure.py`。

```python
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
```

我在本机跑过一次：首字延迟约 329 ms（300 ms 模拟 Prefill + 约 29 ms 其他开销），每字间隔 50 ms。

**第三步：加入真实网络**。任选一种：

- 把 `mock_llm.py` 放到另一个地区的云服务器上，用 `python3 measure.py http://<服务器 IP>:8000` 再测，看 TTFT 增加了几个 RTT
- 对你常用的 AI API 发一个流式请求，用第 4 讲的 `curl -w` 拿到 DNS、TCP、TLS 和首字节时间（加 `-N` 关闭缓冲）

| 场景 | 建连（DNS+TCP+TLS） | 首字延迟 | 网络占首字延迟的比例 |
| --- | --- | --- | --- |
| 本机模拟 |  |  |  |
| 远程模拟 / 真实 API |  |  |  |

**完成标准**

- [ ] 改变 PREFILL 和 PER\_TOKEN，确认测出的数字跟着变
- [ ] 填完表格，说出在你的环境里网络大约占了首字延迟的多少

### 自测题

1. 为什么输入越长，首字延迟越长，但每字间隔变化不大？
2. 边缘节点没有 GPU，为什么仍然能降低大模型 API 的延迟？
3. 为什么把 Prefill 和 Decode 分开部署，会对集群内部网络提出更高要求？

**参考答案**

1. Prefill 要处理全部输入，工作量随输入增长；Decode 每步只生成一个字。
2. 它在离用户近的地方完成 TCP 和 TLS 握手，再用事先建好的长连接把请求转到数据中心，省掉远距离的多次往返。
3. Prefill 生成的 KV 缓存要整体传给 Decode 机器，数据量大，又直接计入用户等待时间。

---

[← 第 12 讲](../part03-ai-cluster/lecture-12.md) · [第四部分：推理与应用](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l13/) · [第 14 讲 →](lecture-14.md)
