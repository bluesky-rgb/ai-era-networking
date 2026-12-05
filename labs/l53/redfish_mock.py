# 带外管理：每台服务器上都有一块独立的小电脑（BMC），有自己的网口和 IP，主机关机甚至死机时也能访问。
# 这里用一个模拟的 BMC 演示 Redfish（BMC 的标准 HTTP/JSON 接口）：查电源、温度，然后远程重启。
# 用法：python3 redfish_mock.py      （真实设备上把地址换成 BMC 的 IP，并带上用户名密码）
import json, threading, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

STATE = {"power": "On", "watts": 9850, "inlet": 24, "gpu": 71}
class BMC(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        routes = {
            "/redfish/v1/Systems/1": {"Id": "1", "PowerState": STATE["power"], "Model": "GPU-Server-8X"},
            "/redfish/v1/Chassis/1/Power": {"PowerControl": [{"PowerConsumedWatts": STATE["watts"] if STATE["power"] == "On" else 35}]},
            "/redfish/v1/Chassis/1/Thermal": {"Temperatures": [
                {"Name": "Inlet", "ReadingCelsius": STATE["inlet"]}, {"Name": "GPU0", "ReadingCelsius": STATE["gpu"]}]},
        }
        self.reply(routes[self.path]) if self.path in routes else self.reply({"error": "not found"}, 404)
    def do_POST(self):
        if self.path == "/redfish/v1/Systems/1/Actions/ComputerSystem.Reset":
            action = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["ResetType"]
            STATE["power"] = "Off" if action == "ForceOff" else "On"
            self.reply({"Status": "OK"})

srv = HTTPServer(("127.0.0.1", 0), BMC)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_port}/redfish/v1"

def get(path): return json.load(urllib.request.urlopen(base + path))
def post(path, obj):
    req = urllib.request.Request(base + path, json.dumps(obj).encode(), {"Content-Type": "application/json"})
    urllib.request.urlopen(req)

def status():
    s, p, t = get("/Systems/1"), get("/Chassis/1/Power"), get("/Chassis/1/Thermal")
    temps = "，".join(f"{x['Name']} {x['ReadingCelsius']}°C" for x in t["Temperatures"])
    print(f"  型号 {s['Model']}，电源 {s['PowerState']}，功耗 {p['PowerControl'][0]['PowerConsumedWatts']} W，{temps}")

print("读取 BMC：");                   status()
print("通过带外网络强制关机：");       post("/Systems/1/Actions/ComputerSystem.Reset", {"ResetType": "ForceOff"}); status()
print("再开机：");                     post("/Systems/1/Actions/ComputerSystem.Reset", {"ResetType": "On"}); status()
