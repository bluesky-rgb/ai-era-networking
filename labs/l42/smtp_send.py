# 手动走一遍 SMTP 对话：每发一条命令，就打印服务器的回应码，看清邮件是怎么「一问一答」送出去的
# 用法：python3 smtp_send.py <SMTP 服务器> <端口>   （实验里用 mailpit：端口 1025，不需要认证）
import socket, sys

host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 1025
s = socket.create_connection((host, port))
f = s.makefile("rb")

def reply():
    while True:                                   # 多行回应以「码-」开头，最后一行是「码 空格」
        line = f.readline().decode().rstrip()
        print("  服务器：", line)
        if line[3:4] != "-":
            return int(line[:3])

def send(cmd):
    print("客户端：", cmd if len(cmd) < 60 else cmd[:60] + "…")
    s.sendall((cmd + "\r\n").encode())
    return reply()

reply()                                           # 220：服务器先打招呼
send("EHLO lab-client")                           # 250：报上自己的名字，服务器列出支持的扩展
send("MAIL FROM:<alice@lab.test>")                # 250：信封上的发件人
send("RCPT TO:<bob@lab.test>")                    # 250：信封上的收件人（可以有多个）
send("DATA")                                      # 354：开始发信件正文
send("From: alice@lab.test\r\nTo: bob@lab.test\r\nSubject: hello from raw SMTP\r\n\r\n"
     "This mail was sent line by line.\r\n.")     # 单独一行「.」表示正文结束；250：已接收
send("QUIT")                                      # 221：再见
