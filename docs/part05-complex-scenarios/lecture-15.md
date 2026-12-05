# 第 15 讲：NAT 与内网穿透（一）

**实践目标：搭好第五部分的实验底座；亲眼验证「内网能出去、外网进不来」；先用端口映射开一个口子，再假设改不了路由器，用自己写的 frp 式中继把内网网站暴露到公网。**

**核心问题：家里的 NAS、公司内网的 GPU 服务器，为什么从外面访问不到？** 因为它们躲在 NAT 后面：NAT 只记得「里面主动发出去的连接」，外面主动进来的包不知道该交给谁，只能丢掉。

### 核心概念

**私有地址**：10.0.0.0/8、172.16.0.0/12、192.168.0.0/16 只在内网有效，互联网上不路由；100.64.0.0/10 是运营商级 NAT（CGNAT）专用。

**SNAT（源地址转换）**：内网电脑发出的包经过路由器时，源地址被换成路由器的公网地址，并在\*\*连接跟踪表（conntrack）\*\*里记下「内网 IP:端口 ↔ 公网 IP:端口」。回包按这张表换回去。外面主动进来的包在表里查不到，于是被丢弃。

**让外面进来的三类办法**：

| 办法 | 原理 | 前提 | 典型工具 |
| --- | --- | --- | --- |
| 端口映射（DNAT） | 在路由器上写死「公网某端口 → 内网某机器」 | 有公网 IP，且能改路由器 | 路由器的「虚拟服务器」、UPnP |
| 反向连接 + 中继 | 内网机器主动连到公网中继并保持，访问者连中继，中继把流量顺着这条连接送进来 | 有一台公网服务器 | frp、ngrok、Cloudflare Tunnel、ssh -R |
| 打洞（P2P） | 双方同时向外发包，在各自的 NAT 上「打开」映射，然后直连 | 需要一个介绍人，且 NAT 类型合适 | STUN、Tailscale、WebRTC（第 16 讲） |

很多家庭宽带没有真正的公网 IP（被套了一层 CGNAT），此时家用路由器上的端口映射也没用，只能靠后两类。

### 类比：公司总机

员工往外打电话，对方看到的是总机号（SNAT），总机记得谁在打哪个电话，回电能转进来。陌生人打总机却说不出分机号，就转不进来。端口映射是让前台记住「拨 8080 就转张三」；中继是张三自己提前打给一个大厅接待员并一直不挂，有人找他时，接待员顺着这条线传话。

### 和 AI 的关系

- 公司内网的 GPU 机器上跑的 Jupyter、推理服务要给外部演示，常用的就是反向隧道
- 穿透等于在防火墙上开了一扇门，暴露的服务必须有身份验证；越来越多安全事件是未加保护的模型服务被人从公网扫到

### 动手实践

```mermaid
flowchart LR
  subgraph lan-a["lan-a 192.168.10.0/24（内网）"]
    pca["pc-a<br/>192.168.10.100"]
  end
  subgraph wan["wan 203.0.113.0/24（模拟公网）"]
    vps["vps<br/>203.0.113.100"]
  end
  subgraph lan-b["lan-b 192.168.20.0/24（内网）"]
    pcb["pc-b<br/>192.168.20.100"]
  end
  pca --- gwa["gw-a（NAT）<br/>内 192.168.10.254<br/>外 203.0.113.10"]
  gwa --- vps
  vps --- gwb["gw-b（NAT）<br/>外 203.0.113.20<br/>内 192.168.20.254"]
  gwb --- pcb
```

第 15–19、21、23 讲都在这张图上做实验：pc-a 和 pc-b 能主动访问 vps，但谁都不能主动访问它们。

**第零步：搭实验底座**（第 15–19、21、23 讲共用）。存为 `lab-up.sh`，运行 `bash lab-up.sh`。

```bash
#!/bin/bash
# 第五部分实验底座：两个藏在 NAT 后面的家庭网络 + 一台公网服务器
#
#   pc-a 192.168.10.100 ── gw-a ──┐                 ┌── gw-b ── pc-b 192.168.20.100
#        (lan-a)     192.168.10.254│  wan 203.0.113.0/24  │192.168.20.254     (lan-b)
#                       203.0.113.10└───── vps ─────┘203.0.113.20
#                                     203.0.113.100
set -e

# 1. 构建一个装好常用网络工具的镜像（只需一次）
docker build -t netlab - <<'DOCKERFILE'
FROM alpine:3.20
RUN apk add --no-cache iproute2 iptables nftables conntrack-tools tcpdump \
    wireguard-tools python3 curl iperf3 bind-tools socat iputils
DOCKERFILE

# 2. 三个网络：公网 wan，两个内网（--internal 表示没有直接出口，只能经过家用路由器）
docker network create --subnet 203.0.113.0/24 wan
docker network create --internal --subnet 192.168.10.0/24 lan-a
docker network create --internal --subnet 192.168.20.0/24 lan-b

run() {
  name=$1; shift
  docker run -d --name "$name" --hostname "$name" --cap-add NET_ADMIN --dns 1.1.1.1 \
    --sysctl net.ipv4.conf.all.rp_filter=0 --sysctl net.ipv4.conf.default.rp_filter=0 \
    "$@" netlab sleep infinity
}

# 3. 公网服务器和两台家用路由器（eth0 = 公网口，eth1 = 内网口）
run vps  --network wan --ip 203.0.113.100
run gw-a --network wan --ip 203.0.113.10 --sysctl net.ipv4.ip_forward=1
run gw-b --network wan --ip 203.0.113.20 --sysctl net.ipv4.ip_forward=1
docker network connect --ip 192.168.10.254 lan-a gw-a
docker network connect --ip 192.168.20.254 lan-b gw-b

# 4. 两台内网电脑
run pc-a --network lan-a --ip 192.168.10.100
run pc-b --network lan-b --ip 192.168.20.100

# 5. 家用路由器的核心：出去的流量做源地址转换（NAT）
docker exec gw-a iptables -t nat -A POSTROUTING -o eth0 -j MASQUERADE
docker exec gw-b iptables -t nat -A POSTROUTING -o eth0 -j MASQUERADE

# 6. 内网电脑的默认网关指向家用路由器
docker exec pc-a ip route replace default via 192.168.10.254
docker exec pc-b ip route replace default via 192.168.20.254

echo "实验底座已就绪。检查路由器网卡：eth0 应为 203.0.113.x，eth1 应为 192.168.x.254"
docker exec gw-a ip -br addr
```

如果最后一行显示 eth0 和 eth1 的地址反了（不同 Docker 版本网卡顺序可能不同），把后面各讲命令里的 eth0 和 eth1 对调。配套的清理脚本 `lab-down.sh` 在脚本压缩包里。

**第一步：验证「出得去、进不来」**。开两个终端：

```bash
# 终端 A：在 vps 上开一个网站，它会打印每个访问者的 IP
docker exec -it vps python3 -m http.server 80

# 终端 B
docker exec pc-a curl -s -o /dev/null http://203.0.113.100   # 终端 A 显示的访问者是谁？
docker exec gw-a conntrack -L                                 # 看 NAT 记下的对照表
docker exec vps ping -c 2 -W 1 192.168.10.100                 # 反过来从公网访问内网
```

**第二步：端口映射**。在 pc-a 上开一个内网网站，然后在 gw-a 上加一条 DNAT：

```bash
docker exec -d pc-a sh -c "mkdir -p /www && echo 'hello from pc-a' > /www/index.html && cd /www && python3 -m http.server 80"
docker exec vps curl -s -m 3 http://203.0.113.10:8080 || echo "进不来"

docker exec gw-a iptables -t nat -A PREROUTING -i eth0 -p tcp --dport 8080 -j DNAT --to-destination 192.168.10.100:80
docker exec vps curl -s http://203.0.113.10:8080             # 这次能看到 hello from pc-a

# 做完删掉这条映射，假设我们改不了路由器
docker exec gw-a iptables -t nat -D PREROUTING -i eth0 -p tcp --dport 8080 -j DNAT --to-destination 192.168.10.100:80
```

**第三步：自己写一个 frp**。中继程序放在 vps 上，存为 `relay.py`：

```python
# 内网穿透中继服务器（放在有公网 IP 的机器上），原理和 frp、ngrok 相同的极简版
# 7000 端口：给内网 agent 连进来（控制连接 + 数据连接）
# 9000 端口：给外部访问者连进来，流量会被转给内网 agent
import asyncio, itertools

control = None            # 内网 agent 的控制连接
waiting = {}              # 编号 -> 等待配对的访问者连接
ids = itertools.count(1)

async def pipe(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    finally:
        writer.close()

async def on_agent(reader, writer):
    global control
    line = (await reader.readline()).decode().split()
    if line[0] == "CTRL":                         # 控制连接：保持住，用来通知「有新访问者」
        control = writer
        print("内网 agent 已上线")
        await reader.read()                       # 一直等到断开
        control = None
    elif line[0] == "DATA":                       # 数据连接：和对应访问者配对后双向转发
        v_reader, v_writer = waiting.pop(int(line[1]))
        await asyncio.gather(pipe(v_reader, writer), pipe(reader, v_writer))

async def on_visitor(reader, writer):
    if control is None:
        writer.close()
        return
    n = next(ids)
    waiting[n] = (reader, writer)
    control.write(f"NEW {n}\n".encode())          # 让 agent 为这个访问者开一条数据连接
    await control.drain()
    print(f"访问者 {n} 来自 {writer.get_extra_info('peername')}")

async def main():
    await asyncio.start_server(on_agent, "0.0.0.0", 7000)
    await asyncio.start_server(on_visitor, "0.0.0.0", 9000)
    print("中继已启动：agent 端口 7000，访问端口 9000")
    await asyncio.Event().wait()

asyncio.run(main())
```

内网 agent 放在 pc-a 上，存为 `agent.py`：

```python
# 内网穿透 agent（放在内网机器上）：主动连出去，把中继转来的访问送到本地服务
# 用法：python3 agent.py <中继 IP> <本地服务端口>
import asyncio, sys

RELAY = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
LOCAL_PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 80

async def pipe(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    finally:
        writer.close()

async def serve_one(n):
    r1, w1 = await asyncio.open_connection(RELAY, 7000)            # 连出去：数据连接
    w1.write(f"DATA {n}\n".encode())
    r2, w2 = await asyncio.open_connection("127.0.0.1", LOCAL_PORT)  # 连本地服务
    await asyncio.gather(pipe(r1, w2), pipe(r2, w1))

async def main():
    reader, writer = await asyncio.open_connection(RELAY, 7000)    # 连出去：控制连接
    writer.write(b"CTRL\n")
    print(f"已连上中继 {RELAY}:7000，把访问转给本地端口 {LOCAL_PORT}")
    while line := await reader.readline():
        n = int(line.decode().split()[1])
        asyncio.create_task(serve_one(n))

asyncio.run(main())
```

运行（前两条各开一个终端，可以看到日志）：

```bash
docker cp relay.py vps:/relay.py && docker cp agent.py pc-a:/agent.py
docker exec -it vps python3 /relay.py                    # 终端 A：公网中继
docker exec -it pc-a python3 /agent.py 203.0.113.100 80  # 终端 B：内网 agent
docker exec pc-b curl -s http://203.0.113.100:9000       # 终端 C：另一个家里的人来访问
```

我在本机用回环地址跑通过这对脚本：访问中继 9000 端口，拿到了内网网站的内容。

**完成标准**

- [ ] 说出第一步里 vps 看到的访问者 IP 是谁，并在 conntrack 输出里找到对应的那一行
- [ ] 解释 vps ping 不通 192.168.10.100 的两个原因（提示：没路由；就算有路由，NAT 也不放行）
- [ ] pc-b 经中继拿到了 hello from pc-a，并画出这次访问一共经过了哪几条 TCP 连接、各是谁发起的
- [ ] 给 relay.py 加一个简单的密码：agent 连上来时必须先发对密码，否则断开

### 自测题

1. 为什么反向中继不需要在内网路由器上做任何配置？
2. 中继方案的带宽和延迟取决于什么？
3. 你家的路由器 WAN 口地址是 100.72.x.x，端口映射为什么不起作用？

**参考答案**

1. 所有连接都是内网 agent 主动向外发起的，NAT 本来就放行。
2. 所有流量都要绕经中继，取决于中继服务器的带宽和它到双方的距离；这就是下一讲要打洞直连的原因。
3. 100.64.0.0/10 是 CGNAT 地址，说明你外面还有一层运营商 NAT，公网访问到不了你的路由器。

---

[← 第 14 讲](../part04-inference-apps/lecture-14.md) · [第五部分：复杂网络场景](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l15/) · [第 16 讲 →](lecture-16.md)
