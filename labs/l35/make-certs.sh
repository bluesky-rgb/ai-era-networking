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
