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
