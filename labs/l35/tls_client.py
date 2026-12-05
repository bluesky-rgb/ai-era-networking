# TLS 客户端：校验服务器证书；加 --cert 参数时出示自己的客户端证书
import socket, ssl, sys

ctx = ssl.create_default_context(cafile="certs/ca.crt")    # 只信任自建 CA（不信任系统里的其他 CA）
if "--cert" in sys.argv:
    ctx.load_cert_chain("certs/client.crt", "certs/client.key")
host = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "localhost"
try:
    with socket.create_connection((host, 8443)) as raw, ctx.wrap_socket(raw, server_hostname=host) as tls:
        cert = tls.getpeercert()
        print(f"连接成功：{tls.version()}，{tls.cipher()[0]}")
        print(f"服务器证书：{dict(x[0] for x in cert['subject'])['commonName']}，由 {dict(x[0] for x in cert['issuer'])['commonName']} 签发，有效期至 {cert['notAfter']}")
        print("服务器说：", tls.recv(100).decode().strip())
except (ssl.SSLError, ConnectionError) as e:
    print("连接失败：", e)
