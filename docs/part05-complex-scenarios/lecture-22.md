# 第 22 讲：负载均衡与 Kubernetes 网络

**实践目标：用 60 行 Python 写一个带健康检查的四层负载均衡器，亲手停掉一个后端看它自动避开；再（可选）在 kind 搭的 Kubernetes 集群里找到 Service 背后的 DNAT 规则，证明它就是第 15 讲的端口映射。**

**核心问题：一个地址背后有很多台机器，请求是怎么被分配的？挂了一台为什么用户无感？** 负载均衡器把请求分给后端，并持续做健康检查，只把流量发给活着的那些。

### 核心概念

|  | 四层（L4） | 七层（L7） |
| --- | --- | --- |
| 看到什么 | IP 和端口 | HTTP 的 URL、头部、Cookie |
| 能做什么 | 按连接分配，快 | 按 URL 路由、改写请求、终结 TLS、灰度发布 |
| 典型工具 | LVS、云厂商的网络负载均衡 | Nginx、Envoy、HAProxy |

**常用分配算法**：轮询、最少连接、一致性哈希（同一个键总是到同一台，后端增减时只影响少量键）。

**Kubernetes 网络的四层积木**：

1. **Pod 网络**：每个 Pod 一个 IP，任意两个 Pod 可以直接互通；由 CNI 插件实现，常见做法就是第 2 讲的路由或第 7 讲的 VXLAN
2. **Service**：一个固定的虚拟 IP，背后是一组 Pod；由 kube-proxy 写成 iptables/IPVS 规则，或由 eBPF 实现，本质是带负载均衡的 DNAT
3. **Ingress / Gateway**：集群的七层入口
4. **NetworkPolicy**：Pod 之间的防火墙规则（第 21 讲）

### 类比：银行叫号

负载均衡器是叫号机：顾客只认银行大门，叫号机把人分到各个窗口；某个窗口暂停服务，就不再叫到它。一致性哈希像「VIP 客户固定找自己的客户经理」。

### 和 AI 的关系

- 大模型推理服务的负载均衡常按提示词前缀做一致性哈希，让相同前缀的请求落到同一个副本、复用已有的 KV 缓存（第 13 讲）
- 大多数 AI 推理平台跑在 Kubernetes 上，排查「服务调不通」时要按上面四层逐层看

### 动手实践

**第一步：自己写负载均衡器**。存为 `lb.py`：

```python
# 极简四层（TCP）负载均衡器：轮询分发 + 健康检查
# 用法：python3 lb.py 后端1:端口 后端2:端口 ...
import asyncio, itertools, sys

BACKENDS = [(h, int(p)) for h, p in (a.split(":") for a in sys.argv[1:])] or \
           [("127.0.0.1", 9001), ("127.0.0.1", 9002), ("127.0.0.1", 9003)]
healthy = set(BACKENDS)
rr = itertools.cycle(BACKENDS)

async def health_check():
    while True:                                   # 每 2 秒试连一次每个后端
        for b in BACKENDS:
            try:
                _, w = await asyncio.wait_for(asyncio.open_connection(*b), 1)
                w.close()
                if b not in healthy:
                    print(f"后端 {b[0]}:{b[1]} 恢复")
                healthy.add(b)
            except (OSError, asyncio.TimeoutError):
                if b in healthy:
                    print(f"后端 {b[0]}:{b[1]} 不健康，暂停分发")
                healthy.discard(b)
        await asyncio.sleep(2)

async def pipe(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    finally:
        writer.close()

async def handle(reader, writer):
    for _ in range(len(BACKENDS)):                # 轮询，跳过不健康的
        b = next(rr)
        if b in healthy:
            break
    else:
        writer.close()
        return
    r2, w2 = await asyncio.open_connection(*b)
    await asyncio.gather(pipe(reader, w2), pipe(r2, writer))

async def main():
    asyncio.create_task(health_check())
    await asyncio.start_server(handle, "0.0.0.0", 8000)
    print(f"负载均衡器监听 8000，后端：{BACKENDS}")
    await asyncio.Event().wait()

asyncio.run(main())
```

**第二步：在本机跑起来**（不需要 Docker）：

```bash
for i in 1 2 3; do mkdir -p b$i && echo "backend $i" > b$i/index.html; (cd b$i && python3 -m http.server 900$i &); done
python3 lb.py &
for i in 1 2 3 4 5 6; do curl -s http://127.0.0.1:8000/; done   # backend 1 2 3 1 2 3
pkill -f "http.server 9002"; sleep 3
for i in 1 2 3 4; do curl -s http://127.0.0.1:8000/; done       # 只剩 backend 1 和 3
```

我在本机跑过：停掉 backend 2 后，负载均衡器打印「不健康，暂停分发」，之后的请求只在 1 和 3 之间轮流。

**第三步：改算法**。把轮询改成「按客户端 IP 哈希」（`writer.get_extra_info('peername')[0]`），验证同一个客户端总是到同一台后端。

**第四步（可选，需要 Docker）：拆开 Kubernetes Service**。安装 [kind](https://kind.sigs.k8s.io/) 和 kubectl 后：

```bash
kind create cluster
kubectl create deployment web --image=nginx --replicas=3
kubectl expose deployment web --port=80
kubectl get pods -o wide                       # 每个 Pod 有自己的 IP
kubectl get svc web                            # Service 的虚拟 IP
docker exec kind-control-plane iptables-save | grep -i "default/web"   # 找到按概率分配的 DNAT 规则
kind delete cluster
```

**完成标准**

- [ ] 停掉一个后端后，用户最多会遇到几次失败？为什么？（提示：健康检查间隔）
- [ ] 完成第三步的哈希版本
- [ ] （可选）在 iptables-save 输出里找到 Service 把流量按 1/3、1/2、1 的概率分给 3 个 Pod 的规则，并解释为什么这样等于平均分配

### 自测题

1. 用普通哈希（取模）做会话保持，后端从 3 台变 4 台会发生什么？一致性哈希怎么缓解？
2. 四层负载均衡器为什么做不到「/api 走 A 组、/static 走 B 组」？
3. Pod 重建后 IP 会变，为什么通过 Service 访问不受影响？

**参考答案**

1. 绝大部分客户端的哈希结果会变，缓存和会话全部失效；一致性哈希只让约 1/4 的键迁移到新后端。
2. 它只看 IP 和端口，看不到 HTTP 请求里的 URL；若是 HTTPS，还必须先解密才看得到。
3. Service 的虚拟 IP 不变，Kubernetes 会自动更新它背后的 Pod 列表和 DNAT 规则。

---

[← 第 21 讲](lecture-21.md) · [第五部分：复杂网络场景](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l22/) · [第 23 讲 →](lecture-23.md)
