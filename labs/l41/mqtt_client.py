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
