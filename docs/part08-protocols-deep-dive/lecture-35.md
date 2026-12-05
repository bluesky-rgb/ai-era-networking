# 第 35 讲：TLS 1.3 与证书

**实践目标：自建一个迷你 CA，给服务器和客户端签发证书；用自己写的 TLS 服务器和客户端跑通单向 TLS 和双向 TLS（mTLS），并亲手制造三种常见的证书错误。**

**核心问题：浏览器凭什么相信对面真的是你的银行？双方从没见过面，又是怎么在公开的网络上商量出一把只有彼此知道的密钥的？** 前者靠证书链：一个你信任的机构替网站担保；后者靠密钥交换：双方各出一半公开的材料，各自算出同一把密钥，而旁听者算不出来。

### 使用场景

HTTPS 网站和 API、邮件加密传输、加密 DNS（DoT/DoH）、VPN 的一部分、服务之间的双向 TLS（服务网格、零信任）、QUIC 内部（第 36 讲）。

### 交互流程：TLS 1.3 握手（1 个往返）

1. **ClientHello**：客户端报出支持的算法、要访问的域名（SNI）、支持的应用协议（ALPN，如 h2、http/1.1），并**直接猜一个算法、附上自己的密钥交换公钥**（key\_share）
2. **ServerHello**：服务器选定算法，附上自己的密钥交换公钥。此刻双方已能各自算出共享密钥，**之后的所有内容都是加密的**
3. **服务器证明身份**（已加密）：发证书链（Certificate），再用证书对应的私钥对整个握手记录签名（CertificateVerify），证明「证书是我的」；最后发 Finished
4. **客户端校验**：证书链能否一路追溯到自己信任的根 CA、是否在有效期内、证书里的名字是否和要访问的域名一致；都通过就发 Finished，开始传数据
5. **如果是双向 TLS**：服务器在第 3 步还会请求客户端证书，客户端在第 4 步一并发送自己的证书和签名

**和 TLS 1.2 的区别**：1.2 要 2 个往返才能发数据，证书是明文传的，还保留了一些不安全的旧算法；1.3 只要 1 个往返，证书加密，只保留有前向保密的算法（就算服务器私钥日后泄露，过去录下的通信也解不开）。会话恢复时还能用 0-RTT 在第一个包就带上数据，代价是这些数据可能被攻击者重放，只能用于不怕重复执行的请求。

### 关键机制

- **证书链**：网站证书 ← 中间 CA 签发 ← 根 CA 签发。根 CA 的证书预装在操作系统和浏览器里，是整个信任的起点
- **名字匹配**：看证书里的 SAN（Subject Alternative Name）字段，不匹配就拒绝，防止「拿 A 网站的证书冒充 B 网站」
- **证书的生命周期**：申请（CSR）→ CA 验证你控制这个域名 → 签发 → 定期续签；Let's Encrypt 等用 ACME 协议自动完成。证书有效期正在变得越来越短，自动续签已经是必须
- **SNI 与 ECH**：SNI 告诉服务器要哪个网站的证书（一个 IP 上可以有很多网站），但它是明文的；ECH（加密的 ClientHello）把它也藏起来

### 动手实践

**第一步：自建 CA 并签发证书**。存为 `make-certs.sh`，运行 `bash make-certs.sh`（需要 openssl，macOS 和 Linux 自带）：

```bash
#!/bin/bash
# 自建一个迷你 CA，并用它签发服务器证书和客户端证书（用于双向 TLS）
set -e
mkdir -p certs && cd certs
# 1. 根 CA：自己给自己签名，并声明「我是 CA，可以给别人签证书」
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout ca.key -out ca.crt -subj "/CN=Lab Root CA" \
  -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign"
# 2. 服务器证书：名字必须和客户端要访问的主机名一致（这里用 localhost 和 127.0.0.1）
openssl req -newkey rsa:2048 -nodes -keyout server.key -out server.csr -subj "/CN=localhost"
cat > server.ext <<'EXT'
basicConstraints=CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectAltName=DNS:localhost,IP:127.0.0.1
authorityKeyIdentifier=keyid
EXT
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 30 -out server.crt -extfile server.ext
# 3. 客户端证书：代表「某个用户或某台设备」的身份
openssl req -newkey rsa:2048 -nodes -keyout client.key -out client.csr -subj "/CN=agent-001"
cat > client.ext <<'EXT'
basicConstraints=CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=clientAuth
authorityKeyIdentifier=keyid
EXT
openssl x509 -req -in client.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 30 -out client.crt -extfile client.ext
echo "证书已生成在 certs/ 目录"
```

生成后用 `openssl x509 -in certs/server.crt -noout -text` 看看证书里都有什么字段。

**第二步：TLS 服务器**。存为 `tls_server.py`：

```python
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
```

**第三步：TLS 客户端**。存为 `tls_client.py`：

```python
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
```

**第四步：跑四种情况**：

```bash
python3 tls_server.py &                 # 单向 TLS
python3 tls_client.py                   # 成功，服务器说 hello 匿名
kill %1
python3 tls_server.py --mtls &          # 双向 TLS
python3 tls_client.py                   # 不带证书：被拒
python3 tls_client.py --cert            # 带证书：成功，服务器识别出身份 agent-001
kill %1
```

我在本机跑过这四种情况，都得到了预期结果，使用的是 TLSv1.3 和 TLS\_AES\_256\_GCM\_SHA384。有一个很有意思的现象：双向 TLS 不带证书时，客户端先打印了「连接成功」，读数据时才收到「certificate required」的拒绝。这是因为 TLS 1.3 里客户端证书是在客户端认为握手完成之后才被服务器检查的。

**第五步：制造三种错误**。分别试一下并记下报错：① 用 `python3 tls_client.py <本机局域网 IP>` 访问（名字不匹配）；② 把客户端里的 `cafile` 删掉改成只信任系统 CA（不信任的签发者）；③ 把 `tls_server.py` 里的 `server.crt`/`server.key` 换成 `client.crt`/`client.key`（证书用途不符：它只被授权用于客户端认证）。再用真实网站看一次完整证书链：`openssl s_client -connect www.example.com:443 -servername www.example.com -showcerts </dev/null`。

**完成标准**

- [ ] 四种情况的结果都和预期一致，并解释为什么双向 TLS 不带证书时客户端会先说「成功」
- [ ] 记录三种错误的报错信息，并对应到交互流程里的第 4 步的哪一项检查
- [ ] 在真实网站的输出里数出证书链有几级，并找到协商出的 TLS 版本和 ALPN

### 自测题

1. 为什么 TLS 1.3 能把握手从 2 个往返压到 1 个？
2. 公司网络的「上网行为管理」为什么要求员工电脑安装公司的根证书？
3. 0-RTT 为什么不能用来发「转账」请求？

**参考答案**

1. 客户端不再等服务器先选算法，而是在第一个包里就猜着附上密钥交换公钥，服务器回复时双方就已经有了共享密钥。
2. 设备要解密 HTTPS 流量，就得临时给每个网站伪造证书；只有安装了签发这些证书的公司根证书，浏览器才不会报错。这也说明了根证书为什么必须谨慎安装。
3. 0-RTT 数据可能被攻击者录下来再发一次（重放），服务器无法完全辨别，转账就可能被执行两次。

---

[← 第 34 讲](lecture-34.md) · [第八部分：协议原理深入](README.md) · [返回目录](../../README.md) · [本讲实验脚本](../../labs/l35/) · [第 36 讲 →](lecture-36.md)
