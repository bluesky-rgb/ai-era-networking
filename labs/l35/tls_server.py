# TLS 服务器：用自建 CA 签发的证书；加 --mtls 参数时还要求客户端出示证书（双向 TLS）
import socket, ssl, sys

ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.minimum_version = ssl.TLSVersion.TLSv1_3
ctx.load_cert_chain("certs/server.crt", "certs/server.key")
if "--mtls" in sys.argv:
    ctx.verify_mode = ssl.CERT_REQUIRED          # 没有合法客户端证书就拒绝握手
    ctx.load_verify_locations("certs/ca.crt")    # 只信任我们自己的 CA 签发的客户端证书

srv = socket.create_server(("0.0.0.0", 8443))
print("TLS 服务器监听 8443", "（要求客户端证书）" if "--mtls" in sys.argv else "")
while True:
    raw, addr = srv.accept()
    try:
        with ctx.wrap_socket(raw, server_side=True) as tls:
            peer = tls.getpeercert()
            who = dict(x[0] for x in peer["subject"])["commonName"] if peer else "匿名"
            print(f"握手成功：{tls.version()}，{tls.cipher()[0]}，客户端身份：{who}")
            tls.sendall(f"hello {who}\n".encode())
    except ssl.SSLError as e:
        print("握手失败：", e.reason)
