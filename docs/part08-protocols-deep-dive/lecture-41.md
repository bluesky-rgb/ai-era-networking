# 第 41 讲：MQTT——物联网的发布 / 订阅

**实践目标：从零写一个极简 MQTT 代理和客户端，亲手做出「发布 → 代理转发 → 订阅者收到」、QoS 1 的确认、保留消息，以及设备断电后代理替它发出的「遗嘱」；再用真正的 Mosquitto 对照。**

**核心问题：几千个传感器、网络时好时坏、设备电量有限——这种场景下 HTTP 的「一问一答」为什么不好用，MQTT 又是怎么解决的？**

### 使用场景

- **物联网设备上报**：温湿度传感器、电表、车载终端上报数据（第 26 讲的 NB-IoT、LoRa 网关后面大多是它）
- **下发指令**：服务器让一台设备开灯、升级固件——设备在 NAT 后面，服务器连不进去，只能让设备主动连上来等消息
- **智能家居**：Home Assistant 等平台把各种设备统一接到一个 MQTT 代理上
- **车联网、工业采集**、以及一些手机推送、聊天系统的底层

### 交互流程

MQTT 有三个角色：**发布者**、**订阅者**和中间的**代理（broker）**。发布者和订阅者互不认识，只认「主题」（如 `home/livingroom/temp`）。所有人都**主动连代理**，这正好适合藏在 NAT 后面的设备。

1. **CONNECT / CONNACK**：设备建立 TCP 连接（默认 1883，加 TLS 是 8883），发 CONNECT，带上客户端 ID、心跳间隔，可选带上「遗嘱」；代理回 CONNACK
2. **SUBSCRIBE / SUBACK**：订阅者告诉代理自己关心哪些主题，支持通配符：`+` 匹配一层，`#` 匹配以下所有层
3. **PUBLISH**：发布者发到代理，代理找出所有匹配的订阅者，逐一转发
4. **PINGREQ / PINGRESP**：一段时间没有数据就发心跳。代理超过心跳间隔的 1.5 倍还没听到设备说话，就认为它掉线了。心跳同时也让 NAT 的连接表项不过期
5. **DISCONNECT**：正常告别。如果没有告别就断了（断电、断网），代理就替它发出遗嘱

报文极小：固定头只有 2 字节起（第一字节的高 4 位是类型、低 4 位是标志，后面是可变长度的「剩余长度」），一个 PINGREQ 就 2 字节。对比 HTTP 请求动辄几百字节的头部，这对按流量计费、靠电池的设备很重要。

### 关键机制

**三种 QoS（只管「这一跳」，发布者→代理、代理→订阅者各算各的）**

| QoS | 流程 | 结果 | 适合 |
| --- | --- | --- | --- |
| 0 最多一次 | PUBLISH，完事 | 可能丢 | 高频上报的传感器读数，丢一个无所谓 |
| 1 至少一次 | PUBLISH → PUBACK，没收到确认就重发 | 不丢，但可能重复 | 告警、事件；接收方要能处理重复 |
| 2 恰好一次 | PUBLISH → PUBREC → PUBREL → PUBCOMP 四步 | 不丢不重 | 计费、指令；代价是多两个往返 |

可能会问：下面已经是 TCP 了，为什么还要自己确认？因为 TCP 只保证「这条连接还活着时」数据到了对方内核。连接一断，发送缓冲区里没确认的数据就没了，应用也不知道哪些到了。MQTT 的确认加上「持久会话」（重连后代理记得你的订阅和未送达的消息），是跨连接的。

- **保留消息（retained）**：代理为每个主题记住最后一条带保留标志的消息，新订阅者一上来就能拿到「当前状态」，不用等下一次上报
- **遗嘱（Last Will）**：连接时预先交给代理一条消息。常见用法：上线时发保留的 `online`，遗嘱是保留的 `offline`——这样任何时候订阅这个主题都能知道设备在不在线
- **对比其他消息系统**：Kafka 是按分区持久化的日志，适合服务器之间的大吞吐和回放；AMQP（RabbitMQ）有丰富的路由和队列语义；MQTT 的重点是海量、弱网、轻量的终端。常见架构是设备用 MQTT 接入，代理再把数据桥接进 Kafka 供后端分析
- **CoAP**：更受限的设备（连 TCP 都嫌重）用它，跑在 UDP 上，语义像精简版 HTTP
- **安全**：公网上大量 MQTT 代理没开认证，任何人订阅 `#` 就能看到所有设备的数据。生产环境必须 TLS + 认证 + 按主题限制权限

### 动手实践

**第一步：从零写一个代理**。存为 `mini_broker.py`：

```python
# 极简 MQTT 代理（broker）：支持 CONNECT、SUBSCRIBE、PUBLISH（QoS 0/1）、保留消息、遗嘱和心跳
# 只为看懂原理：不做认证、不支持通配符和 QoS 2。用法：python3 mini_broker.py   （监听 1883）
import asyncio, struct

subs = {}        # 主题 -> 订阅它的连接集合
retained = {}    # 主题 -> 最后一条保留消息

def packet(ptype, body, flags=0):                       # 固定头：类型(4 位)+标志(4 位)，再加「剩余长度」
    n, length = len(body), b""
    while True:
        b, n = n % 128, n // 128
        length += bytes([b | (0x80 if n else 0)])
        if not n:
            return bytes([ptype << 4 | flags]) + length + body

def s(text):                                            # MQTT 字符串：2 字节长度 + UTF-8
    return struct.pack("!H", len(text.encode())) + text.encode()

async def read_packet(r):
    first = (await r.readexactly(1))[0]
    mult, length = 1, 0
    while True:
        b = (await r.readexactly(1))[0]
        length += (b & 0x7F) * mult
        mult *= 128
        if not b & 0x80:
            break
    return first >> 4, first & 0x0F, await r.readexactly(length)

def publish(topic, payload, retain=False):
    for w in list(subs.get(topic, ())):
        w.write(packet(3, s(topic) + payload))          # 转发给订阅者时用 QoS 0
    if retain:
        retained[topic] = payload

async def handle(r, w):
    will, client = None, "?"
    try:
        ptype, _, body = await read_packet(r)
        assert ptype == 1                               # 第一个包必须是 CONNECT
        flags, keepalive = body[7], struct.unpack("!H", body[8:10])[0]
        off = 10
        n = struct.unpack("!H", body[off:off + 2])[0]; client = body[off + 2:off + 2 + n].decode(); off += 2 + n
        if flags & 0x04:                                # 带了遗嘱：连接异常断开时替它发出去
            n = struct.unpack("!H", body[off:off + 2])[0]; wt = body[off + 2:off + 2 + n].decode(); off += 2 + n
            n = struct.unpack("!H", body[off:off + 2])[0]; will = (wt, body[off + 2:off + 2 + n], bool(flags & 0x20))
        w.write(packet(2, b"\x00\x00"))                 # CONNACK：0 = 接受
        print(f"[{client}] 已连接，心跳间隔 {keepalive}s，遗嘱：{will[0] if will else '无'}")
        while True:
            ptype, pflags, body = await asyncio.wait_for(read_packet(r), keepalive * 1.5 if keepalive else None)
            if ptype == 8:                              # SUBSCRIBE
                pid = body[:2]; n = struct.unpack("!H", body[2:4])[0]; topic = body[4:4 + n].decode()
                subs.setdefault(topic, set()).add(w)
                w.write(packet(9, pid + b"\x00"))       # SUBACK
                print(f"[{client}] 订阅 {topic}")
                if topic in retained:                   # 新订阅者立刻收到保留消息
                    w.write(packet(3, s(topic) + retained[topic], flags=1))
            elif ptype == 3:                            # PUBLISH
                qos, retain = (pflags >> 1) & 3, pflags & 1
                n = struct.unpack("!H", body[:2])[0]; topic = body[2:2 + n].decode(); off = 2 + n
                if qos:
                    w.write(packet(4, body[off:off + 2])); off += 2   # PUBACK：带回同一个报文 ID
                print(f"[{client}] 发布 {topic} QoS{qos}{' 保留' if retain else ''}：{body[off:].decode()}")
                publish(topic, body[off:], retain)
            elif ptype == 12:                           # PINGREQ -> PINGRESP
                w.write(packet(13, b""))
            elif ptype == 14:                           # DISCONNECT：正常告别，不发遗嘱
                will = None
                break
    except (asyncio.IncompleteReadError, asyncio.TimeoutError, ConnectionError):
        print(f"[{client}] 连接异常断开或心跳超时")
    for ws in subs.values():
        ws.discard(w)
    if will:
        print(f"[{client}] 替它发出遗嘱 → {will[0]}")
        publish(*will)
    w.close()

async def main():
    await asyncio.start_server(handle, "0.0.0.0", 1883)
    print("MQTT 代理监听 1883")
    await asyncio.Event().wait()

asyncio.run(main())
```

**第二步：从零写客户端**。存为 `mqtt_client.py`，它有三种模式：订阅、发布，和一个带遗嘱上线后「断电」的模拟设备：

```python
# 手写 MQTT 客户端：拼出 CONNECT / SUBSCRIBE / PUBLISH 报文，打印收到的每个包
# 用法：python3 mqtt_client.py sub <主题> [代理]                 订阅并一直接收
#       python3 mqtt_client.py pub <主题> <消息> [代理] [--retain] [--qos1]
#       python3 mqtt_client.py dev <代理>                          模拟设备：带遗嘱上线，然后被强制杀掉
import asyncio, os, struct, sys

NAMES = {2: "CONNACK", 3: "PUBLISH", 4: "PUBACK", 9: "SUBACK", 13: "PINGRESP"}

def packet(ptype, body, flags=0):
    n, length = len(body), b""
    while True:
        b, n = n % 128, n // 128
        length += bytes([b | (0x80 if n else 0)])
        if not n:
            return bytes([ptype << 4 | flags]) + length + body

def s(text):
    return struct.pack("!H", len(text.encode())) + text.encode()

def connect(client_id, keepalive=10, will=None):
    flags = 0x02                                          # 清除会话
    tail = s(client_id)
    if will:                                              # 遗嘱：主题 + 消息，并要求保留
        flags |= 0x04 | 0x20
        tail += s(will[0]) + s(will[1])
    return packet(1, s("MQTT") + bytes([4, flags]) + struct.pack("!H", keepalive) + tail)

async def read_packet(r):
    first = (await r.readexactly(1))[0]
    mult, length = 1, 0
    while True:
        b = (await r.readexactly(1))[0]
        length += (b & 0x7F) * mult; mult *= 128
        if not b & 0x80:
            break
    return first >> 4, first & 0x0F, await r.readexactly(length)

def show(ptype, flags, body):
    if ptype == 3:
        n = struct.unpack("!H", body[:2])[0]
        print(f"收到 PUBLISH{'（保留消息）' if flags & 1 else ''} {body[2:2 + n].decode()}：{body[2 + n:].decode()}")
    else:
        print("收到", NAMES.get(ptype, ptype), body.hex())

async def main():
    mode, args = sys.argv[1], sys.argv[2:]
    flags = [a for a in args if a.startswith("--")]; args = [a for a in args if not a.startswith("--")]
    host = {"sub": 1, "pub": 2, "dev": 0}[mode]
    host = args[host] if len(args) > host else "127.0.0.1"
    r, w = await asyncio.open_connection(host, 1883)
    if mode == "dev":
        w.write(connect("sensor-1", keepalive=5, will=("devices/sensor-1/status", "offline")))
        show(*await read_packet(r))
        w.write(packet(3, s("devices/sensor-1/status") + b"online", flags=1))   # 上线时发一条保留的 online
        print("设备上线；现在不发心跳也不告别，直接退出，模拟断电")
        await asyncio.sleep(0.5)
        os._exit(0)
    w.write(connect(f"{mode}-{os.getpid()}"))
    show(*await read_packet(r))
    if mode == "sub":
        w.write(packet(8, b"\x00\x01" + s(args[0]) + b"\x00", flags=2))  # SUBSCRIBE 的标志位固定为 2
        while True:
            show(*await read_packet(r))
    qos = 1 if "--qos1" in flags else 0
    fl = (qos << 1) | (1 if "--retain" in flags else 0)
    w.write(packet(3, s(args[0]) + (b"\x00\x07" if qos else b"") + args[1].encode(), flags=fl))
    if qos:
        show(*await read_packet(r))                       # QoS 1：等代理回 PUBACK
    w.write(packet(14, b""))                              # DISCONNECT：正常告别
    await w.drain(); w.close()

asyncio.run(main())
```

**第三步：在三个终端里跑起来**

```bash
python3 mini_broker.py                                             # 终端 1：代理
python3 mqtt_client.py sub devices/sensor-1/status                 # 终端 2：订阅者
python3 mqtt_client.py pub devices/sensor-1/status hello --qos1    # 终端 3：发一条 QoS 1
python3 mqtt_client.py dev                                         # 终端 3：模拟设备上线后断电
# 关掉终端 2，再重新订阅一次：虽然之后没人再发布，仍然立刻收到一条保留消息
```

我在本机实测的结果：发布端收到 `PUBACK 0007`（带回了自己的报文 ID 7）。订阅者依次收到 `hello`、`online`、`offline`——最后这条是设备断开后代理替它发的遗嘱，代理日志里有「\[sensor-1\] 替它发出遗嘱」。重新订阅时立刻收到 `PUBLISH（保留消息） devices/sensor-1/status：offline`。

注意：本机实验里进程退出时内核会发 FIN，所以代理立刻就知道断了。真正断电或断网时没有任何包发出来，代理要等到心跳间隔的 1.5 倍（这里是 7.5 秒）才判定掉线。可以在第四步用防火墙丢包来模拟这种情况。

**第四步：换成真正的 Mosquitto，放进实验底座**（需要 Docker，我未在本机实测）

```bash
# 代理放在公网 203.0.113.60；pc-a 和 pc-b 都在各自的 NAT 后面
docker run -d --name broker --network wan --ip 203.0.113.60 eclipse-mosquitto:2 mosquitto -c /mosquitto-no-auth.conf
for h in pc-a pc-b; do docker exec $h apk add --no-cache mosquitto-clients >/dev/null; done

docker exec -d pc-b mosquitto_sub -h 203.0.113.60 -t 'home/#' -v           # 订阅 home 下所有主题
docker exec pc-a mosquitto_pub -h 203.0.113.60 -t home/livingroom/temp -m 23.5 -q 1
docker exec pc-a mosquitto_sub -h 203.0.113.60 -t 'home/#' -v -C 1 -d     # -d 打印每个报文类型

# 模拟「断网而不是正常退出」：设备带遗嘱上线后，在 gw-a 上把它的包全部丢掉
docker exec -d pc-a mosquitto_sub -h 203.0.113.60 -t dummy -k 5 --will-topic home/pc-a/status --will-payload offline --will-retain
sleep 2; docker exec gw-a iptables -I FORWARD -s 192.168.10.100 -j DROP
# 大约 7.5 秒后 pc-b 收到 home/pc-a/status offline；结束后用 iptables -D 删掉这条规则

docker exec gw-a tcpdump -i eth0 -nn -X port 1883 -c 10                  # 对照报文：明文，主题和内容一览无余
```

**完成标准**

- [ ] 用自己写的代理跑通了发布、订阅、QoS 1 确认、保留消息和遗嘱
- [ ] 用 Mosquitto 跨两个 NAT 通信成功，并能解释为什么不需要任何端口映射
- [ ] 在断网实验里量出了遗嘱发出的延迟，并和心跳参数对应起来
- [ ] 在抓包里认出 CONNECT、PUBLISH 的第一个字节（`10`、`30`/`32`）

### 自测题

1. 一个经常进出地下车库的车载设备，心跳间隔设 10 秒和 10 分钟各有什么利弊？
2. 温度传感器每秒上报一次，用 QoS 0 还是 QoS 1？「远程开锁」指令呢？
3. 为什么 MQTT 设备不需要公网 IP 就能收到服务器下发的指令？代价是什么？

**参考答案**

1. 10 秒：掉线很快被发现、NAT 表项不会过期，但耗电耗流量；10 分钟：省电，但掉线要十几分钟才知道，而且运营商 NAT 可能早就把空闲连接清掉了，设备自己却不知道。实际上常取 30–60 秒，并配合断线后的退避重连。
2. 温度用 QoS 0，丢一个下一秒就有新的；开锁指令要至少 QoS 1，并且设备要能识别重复指令（用指令 ID 去重），或用 QoS 2。
3. 设备主动连上代理并一直保持这条 TCP 连接，指令顺着已有连接下来——和第 15 讲反向连接的思路一样。代价是代理要同时维持海量长连接，设备要不停发心跳。

---

[← 第 40 讲](lecture-40.md) · [第八部分：协议原理深入](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l41/) · [第 42 讲 →](lecture-42.md)
