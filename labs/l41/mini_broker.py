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
