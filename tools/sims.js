/* 互动实验：每个 <div class="sim" data-sim="名字"> 在滚动到附近时初始化。
   纯原生 JS，无外部依赖；模型与 labs/ 下对应的 Python 脚本一致。 */
(function () {
"use strict";
var NS = "http://www.w3.org/2000/svg";
var SIMS = {};

/* ---------- 小工具 ---------- */
function el(tag, attrs, kids) {
  var e = document.createElement(tag);
  for (var k in attrs || {}) {
    var v = attrs[k];
    if (k === "text") e.textContent = v;
    else if (k === "html") e.innerHTML = v;
    else if (k.slice(0, 2) === "on") e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v);
  }
  (kids || []).forEach(function (c) { if (c != null) e.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
  return e;
}
function sv(tag, attrs, parent) {
  var e = document.createElementNS(NS, tag);
  for (var k in attrs || {}) { if (k === "text") e.textContent = attrs[k]; else e.setAttribute(k, attrs[k]); }
  if (parent) parent.appendChild(e);
  return e;
}
var probe;
function C(name) {            // 读取 CSS 变量解析后的颜色，给 canvas 用
  if (!probe) { probe = el("span", { style: "display:none" }); document.body.appendChild(probe); }
  probe.style.color = name.charAt(0) === "#" || name.indexOf("(") > 0 ? name : "var(--" + name + ")";
  return getComputedStyle(probe).color;
}
function rng(seed) { var s = seed >>> 0 || 1; return function () { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; }; }
function pct(x) { return Math.round(x * 100) + "%"; }
function hue(i, n) { return "hsl(" + Math.round(i * 360 / n + 200) % 360 + " 65% 52%)"; }

function slider(label, min, max, step, val, fmt, on) {
  var out = el("output"), inp = el("input", { type: "range", min: min, max: max, step: step, value: val, "aria-label": label });
  function upd() { out.textContent = fmt(+inp.value); }
  inp.addEventListener("input", function () { upd(); on(+inp.value); });
  upd();
  var w = el("label", { class: "sl" }, [el("span", { text: label }), inp, out]);
  w.set = function (v) { inp.value = v; upd(); };
  return w;
}
function seg(opts, val, on) {
  var w = el("div", { class: "seg", role: "group" });
  opts.forEach(function (o) {
    var b = el("button", { type: "button", text: o[1] });
    if (o[0] === val) b.classList.add("on");
    b.onclick = function () { w.querySelectorAll("button").forEach(function (x) { x.classList.toggle("on", x === b); }); on(o[0]); };
    w.appendChild(b);
  });
  return w;
}
function btn(text, on, cls) { return el("button", { type: "button", class: "sbtn " + (cls || ""), text: text, onclick: on }); }
function stat(label, cls) {
  var v = el("b"), s = el("small"), e = el("div", { class: "stat " + (cls || "") }, [v, el("span", { text: label }), s]);
  e.set = function (x, sub, tone) { v.textContent = x; s.textContent = sub || ""; e.dataset.tone = tone || ""; };
  return e;
}
function legend(items) {
  return el("div", { class: "legend" }, items.map(function (it) {
    return el("span", {}, [el("i", { style: "background:" + (it[0].charAt(0) === "#" || it[0].indexOf("(") > 0 ? it[0] : "var(--" + it[0] + ")") + (it[2] ? ";height:0;border-top:2px dashed currentColor;color:var(--" + it[0] + ")" : "") }), it[1]]);
  }));
}
function note(html) { return el("p", { class: "sim-note", html: html }); }

/* 折线图：series [{color, pts:[[x,y]], dash, hidden}]，hlines [{y,label,color}] */
function chart(canvas, o) {
  var dpr = window.devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight;
  if (!W) return;
  canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
  var g = canvas.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
  var L = 40, R = 10, T = 12, B = 28, pw = W - L - R, ph = H - T - B;
  var x0 = o.xmin || 0, xmax = o.xmax, ymax = o.ymax;
  function X(x) { return L + (x - x0) / (xmax - x0) * pw; }
  function Y(y) { return T + ph - Math.max(0, Math.min(y, ymax * 1.06)) / ymax * ph; }
  g.font = "11px system-ui,-apple-system,sans-serif"; g.lineWidth = 1;
  var line = C("line"), mute = C("mute");
  (o.yticks || [0, ymax / 2, ymax]).forEach(function (t) {
    g.strokeStyle = line; g.beginPath(); g.moveTo(L, Math.round(Y(t)) + .5); g.lineTo(W - R, Math.round(Y(t)) + .5); g.stroke();
    g.fillStyle = mute; g.textAlign = "right"; g.fillText(o.yfmt ? o.yfmt(t) : String(Math.round(t)), L - 6, Y(t) + 4);
  });
  g.fillStyle = mute; g.textAlign = "left"; g.fillText(o.xfmt ? o.xfmt(x0) : String(x0), L, H - 8);
  g.textAlign = "right"; g.fillText(o.xfmt ? o.xfmt(xmax) : String(xmax), W - R, H - 8);
  g.textAlign = "center"; g.fillText(o.xlabel || "", L + pw / 2, H - 8);
  (o.hlines || []).forEach(function (h) {
    var c = C(h.color || "mute"); g.save(); g.setLineDash([5, 4]); g.strokeStyle = c; g.beginPath();
    g.moveTo(L, Y(h.y)); g.lineTo(W - R, Y(h.y)); g.stroke(); g.restore();
  });
  o.series.forEach(function (s) {
    if (s.hidden || !s.pts.length) return;
    g.save(); g.strokeStyle = C(s.color); g.lineWidth = s.width || 2; g.lineJoin = "round";
    if (s.dash) g.setLineDash(s.dash);
    g.beginPath();
    s.pts.forEach(function (p, i) { var x = X(p[0]), y = Y(p[1]); if (i) g.lineTo(x, y); else g.moveTo(x, y); });
    g.stroke(); g.restore();
    (s.dots || []).forEach(function (p) { g.fillStyle = C("bad"); g.beginPath(); g.arc(X(p[0]), Y(p[1]), 2.6, 0, 7); g.fill(); });
  });
  (o.hlines || []).forEach(function (h) {      // 标签最后画，带底色，不被曲线盖住
    g.font = "600 11px system-ui,-apple-system,sans-serif";
    var tw = g.measureText(h.label).width, x = W - R - tw - 6, y = Y(h.y) - 16;
    g.fillStyle = C("panel"); g.globalAlpha = .9; g.fillRect(x - 4, y, tw + 8, 15); g.globalAlpha = 1;
    g.fillStyle = C(h.color || "mute"); g.textAlign = "left"; g.fillText(h.label, x, y + 11);
  });
}
function bars(canvas, o) {   // 简单柱状图：o.items [{label, value, color}], o.ymax, o.fmt
  var dpr = window.devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight;
  if (!W) return;
  canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
  var g = canvas.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
  var n = o.items.length, B = 22, T = 18, bw = Math.min(56, (W - 20) / n * .7), gap = (W - 20 - bw * n) / n;
  g.font = "11px system-ui,-apple-system,sans-serif"; g.textAlign = "center";
  o.items.forEach(function (it, i) {
    var x = 10 + gap / 2 + i * (bw + gap), h = (H - B - T) * Math.min(1, it.value / o.ymax);
    g.fillStyle = C(it.color || "acc"); g.fillRect(x, H - B - h, bw, h);
    g.fillStyle = C("mute"); g.fillText(it.label, x + bw / 2, H - 6);
    if (it.value > 0) { g.fillStyle = C("ink"); g.fillText(o.fmt ? o.fmt(it.value) : String(it.value), x + bw / 2, H - B - h - 5); }
  });
}
function onVisible(node, cb) {
  if (!("IntersectionObserver" in window)) { cb(true); return; }
  new IntersectionObserver(function (es) { es.forEach(function (e) { cb(e.isIntersecting); }); }, { rootMargin: "100px" }).observe(node);
}
function onResize(fn) { var t; addEventListener("resize", function () { clearTimeout(t); t = setTimeout(fn, 120); }); }
function onTheme(fn) { try { matchMedia("(prefers-color-scheme: dark)").addEventListener("change", fn); } catch (e) {} }

/* ====================================================================
   1. 封装与解封装（第 1 讲）
   ==================================================================== */
SIMS.encap = function (root) {
  var LAYER = {
    eth: ["以太网头", "c1", 2], eth2: ["新以太网头", "c1", 2], ip: ["IP 头", "c2", 2], ip2: ["IP 头（TTL 63）", "c2", 2.4],
    tcp: ["TCP 头", "c3", 2], data: ["HTTP 数据", "c4", 3], fcs: ["FCS", "c1", 1], bits: ["0101 1100 0011 1010 0110 …", "mute", 10]
  };
  var STEPS = [
    { at: 0, layers: ["data"], hi: "data", t: "应用层：写好要发的内容",
      d: "浏览器要访问 example.com，先生成一段 HTTP 请求。这时它只是一段文字，还不知道怎么送出去。",
      f: [["HTTP 请求", "GET / HTTP/1.1　Host: example.com"]] },
    { at: 0, layers: ["tcp", "data"], hi: "tcp", t: "传输层：加上 TCP 头",
      d: "操作系统加上 TCP 头。目的端口 80 表示交给对方的网页服务；源端口是系统随机挑的，用来区分你电脑上的不同连接。",
      f: [["源端口", "51234（随机）"], ["目的端口", "80（HTTP）"], ["序号", "保证顺序、发现丢包"]] },
    { at: 0, layers: ["ip", "tcp", "data"], hi: "ip", t: "网络层：加上 IP 头",
      d: "再加上 IP 头，写明从哪台机器到哪台机器。这一对地址在整个旅程中都不会变。",
      f: [["源 IP", "192.168.1.10（你的电脑）"], ["目的 IP", "93.184.216.34（服务器）"], ["TTL", "64，每经过一个路由器减 1"]] },
    { at: 0, layers: ["eth", "ip", "tcp", "data", "fcs"], hi: "eth", t: "链路层：加上以太网头和校验",
      d: "服务器不在本网段，所以<b>目的 MAC 填的是家里路由器（网关）的 MAC</b>，不是服务器的。尾部 FCS 用来检查传输中有没有出错。",
      f: [["源 MAC", "aa:aa:aa:00:00:01（你的网卡）"], ["目的 MAC", "bb:bb:bb:00:00:fe（网关）"], ["FCS", "校验码"]] },
    { at: 0, layers: ["bits"], hi: "bits", t: "物理层：变成电信号或光信号",
      d: "网卡把整个帧变成一串 0 和 1，用电压、光或无线电波发出去。",
      f: [["介质", "网线、光纤、Wi-Fi 各有各的编码方式（第 49 讲）"]] },
    { at: 1, layers: ["eth", "ip", "tcp", "data", "fcs"], look: "eth", t: "交换机：只看 MAC，原样转发",
      d: "交换机只读<b>目的 MAC</b>，查「MAC → 端口」表，从通往路由器的那个口送出去。它不拆包，也不改任何内容。",
      f: [["查表", "bb:bb:bb:00:00:fe → 端口 1"], ["改动", "无"]] },
    { at: 2, layers: ["eth2", "ip2", "tcp", "data", "fcs"], hi: "eth2", look: "ip2", t: "路由器：换掉以太网头，TTL 减 1",
      d: "路由器拆掉旧的以太网头，按<b>目的 IP</b> 查路由表决定下一跳，把 TTL 减 1，再换上新的以太网头。<b>IP 地址全程不变，MAC 地址一跳一换。</b>",
      f: [["查表", "93.184.216.34 → 下一跳：运营商"], ["TTL", "64 → 63"], ["新的源 MAC", "路由器出口网卡"], ["新的目的 MAC", "运营商设备"]] },
    { at: 3, layers: ["data"], hi: "data", t: "服务器：逐层拆开",
      d: "经过一串路由器后到达服务器。网卡核对 MAC 和 FCS，内核看 IP 确认是给自己的，再按 TCP 目的端口 80 交给网页服务。拆到最后，只剩最初那段 HTTP 请求。",
      f: [["结果", "网页服务收到 GET / HTTP/1.1"]] }
  ];
  var i = 0, timer = null;
  var topo = sv("svg", { viewBox: "0 0 600 96", class: "sim-svg", role: "img", "aria-label": "数据包经过的设备" });
  var X = [60, 220, 380, 545], names = ["你的电脑", "交换机", "路由器", "服务器"];
  sv("line", { x1: 60, y1: 38, x2: 380, y2: 38, class: "wire" }, topo);
  sv("line", { x1: 380, y1: 38, x2: 545, y2: 38, class: "wire dashed" }, topo);
  sv("text", { x: 462, y: 28, class: "svg-small", "text-anchor": "middle", text: "互联网 …" }, topo);
  X.forEach(function (x, k) {
    sv("rect", { x: x - 24, y: 22, width: 48, height: 32, rx: 7, class: "node" }, topo);
    sv("text", { x: x, y: 84, "text-anchor": "middle", class: "svg-label", text: names[k] }, topo);
  });
  var dot = sv("circle", { cx: 60, cy: 38, r: 9, class: "pkt-dot" }, topo);
  var title = el("h4", { class: "sim-step" }), pkt = el("div", { class: "pkt" }), desc = el("p", { class: "sim-desc" }), fields = el("dl", { class: "fields" });
  var prev = btn("上一步", function () { stop(); go(i - 1); }), next = btn("下一步", function () { stop(); go(i + 1); }, "primary");
  var play = btn("自动播放", function () { if (timer) stop(); else { if (i === STEPS.length - 1) go(0); timer = setInterval(function () { if (i < STEPS.length - 1) go(i + 1); else stop(); }, 2600); play.textContent = "暂停"; } });
  function stop() { clearInterval(timer); timer = null; play.textContent = "自动播放"; }
  var dots = el("div", { class: "dots" });
  STEPS.forEach(function (_, k) { dots.appendChild(el("button", { type: "button", "aria-label": "第 " + (k + 1) + " 步", onclick: function () { stop(); go(k); } })); });
  function go(k) {
    i = Math.max(0, Math.min(STEPS.length - 1, k));
    var s = STEPS[i];
    title.textContent = (i + 1) + " / " + STEPS.length + "　" + s.t;
    dot.setAttribute("cx", X[s.at]);
    pkt.innerHTML = "";
    s.layers.forEach(function (name) {
      var L = LAYER[name];
      var b = el("span", { class: "seg-l" + (name === s.hi ? " new" : "") + (name === s.look ? " look" : ""), style: "flex:" + L[2] + ";--c:var(--" + L[1] + ")" }, [L[0]]);
      if (name === s.look) b.appendChild(el("em", { text: "读这里" }));
      pkt.appendChild(b);
    });
    desc.innerHTML = s.d;
    fields.innerHTML = "";
    s.f.forEach(function (f) { fields.appendChild(el("dt", { text: f[0] })); fields.appendChild(el("dd", { text: f[1] })); });
    prev.disabled = i === 0; next.disabled = i === STEPS.length - 1;
    dots.querySelectorAll("button").forEach(function (b, k2) { b.classList.toggle("on", k2 === i); });
  }
  root.append(topo, title, pkt, desc, fields, el("div", { class: "sim-controls" }, [prev, next, play, dots]));
  go(0);
};

/* ====================================================================
   2. 最长前缀匹配（第 2 讲）
   ==================================================================== */
SIMS.lpm = function (root) {
  var ROUTES = [
    ["0.0.0.0", 0, "默认路由 → 运营商"], ["10.0.0.0", 8, "公司内网核心"], ["10.1.0.0", 16, "北京机房"],
    ["10.1.2.0", 24, "AI 训练集群"], ["10.1.2.128", 25, "GPU 存储网段"], ["192.168.1.0", 24, "本地办公网"]
  ];
  function toInt(s) {
    var p = s.trim().split(".");
    if (p.length !== 4) return null;
    var v = 0;
    for (var k = 0; k < 4; k++) { if (!/^\d{1,3}$/.test(p[k]) || +p[k] > 255) return null; v = v * 256 + (+p[k]); }
    return v;
  }
  function bit(v, k) { return Math.floor(v / Math.pow(2, 31 - k)) % 2; }
  var input = el("input", { type: "text", value: "10.1.2.200", inputmode: "decimal", class: "ip-in", "aria-label": "目的 IP 地址" });
  var chips = el("div", { class: "chips" });
  ["10.1.2.200", "10.1.2.5", "10.1.9.9", "10.200.0.1", "192.168.1.20", "8.8.8.8"].forEach(function (ip) {
    chips.appendChild(btn(ip, function () { input.value = ip; run(); }, "chip"));
  });
  var ipBits = el("div", { class: "bits head" }), list = el("div", { class: "routes" }), verdict = el("div", { class: "verdict" });
  function bitsRow(v, len, ip, matched) {
    var row = el("div", { class: "bits" }), mism = -1;
    for (var k = 0; k < 32; k++) {
      var b = bit(v, k), cls = "";
      if (ip != null) {
        if (k >= len) cls = "skip";
        else if (mism < 0 && b !== bit(ip, k)) { mism = k; cls = "bad"; }
        else cls = mism >= 0 ? "skip" : "ok";
      }
      var span = el("i", { class: cls + (k % 8 === 7 && k < 31 ? " gap" : "") }, [String(b)]);
      row.appendChild(span);
    }
    return row;
  }
  function run() {
    var ip = toInt(input.value);
    input.classList.toggle("err", ip == null);
    list.innerHTML = ""; ipBits.innerHTML = "";
    if (ip == null) { verdict.innerHTML = "请输入形如 <code>10.1.2.200</code> 的 IPv4 地址"; return; }
    ipBits.appendChild(el("span", { class: "rlabel", text: "目的地址 " + input.value.trim() }));
    ipBits.appendChild(bitsRow(ip, 32, null));
    var best = -1, hits = 0;
    ROUTES.forEach(function (r, k) {
      var net = toInt(r[0]), len = r[1], ok = true;
      for (var j = 0; j < len; j++) if (bit(net, j) !== bit(ip, j)) { ok = false; break; }
      r.ok = ok; if (ok) { hits++; if (best < 0 || len > ROUTES[best][1]) best = k; }
    });
    ROUTES.forEach(function (r, k) {
      var net = toInt(r[0]);
      var card = el("div", { class: "route" + (r.ok ? " hit" : "") + (k === best ? " best" : "") }, [
        el("div", { class: "rtop" }, [el("code", { text: r[0] + "/" + r[1] }), el("span", { text: r[2] }),
          el("b", { text: k === best ? "✓ 选中" : r.ok ? "匹配" : "不匹配" })]),
        r[1] ? bitsRow(net, r[1], ip) : el("div", { class: "bits none", text: "/0 不比较任何位，所有地址都匹配" })
      ]);
      list.appendChild(card);
    });
    var b = ROUTES[best];
    verdict.innerHTML = "有 <b>" + hits + "</b> 条路由匹配，路由器选<b>前缀最长</b>的 <code>" + b[0] + "/" + b[1] + "</code>，发往「" + b[2] + "」。" +
      (b[1] === 0 ? "没有更具体的路由，只能走默认路由。" : "前缀越长，说明这条路由描述的范围越具体。");
  }
  input.addEventListener("input", run);
  root.append(el("div", { class: "sim-controls" }, [input, chips]), ipBits, list, verdict,
    legend([["good", "前缀内相同的位"], ["bad", "第一个不同的位"], ["line", "不参与比较"]]));
  run();
};

/* ====================================================================
   3. 拥塞控制：Reno / CUBIC / BBR（第 3、34 讲）
   ==================================================================== */
SIMS.cwnd = function (root) {
  var P = { bdp: 100, buf: 50, loss: 0, seed: 7 }, ROUNDS = 300;
  var ALG = [["reno", "Reno", "c1"], ["cubic", "CUBIC", "c2"], ["bbr", "BBR", "c3"]];
  var show = { reno: true, cubic: true, bbr: true };
  function simulate(algo) {
    var r = rng(P.seed * 31 + algo.length), cap = P.bdp + P.bdp * P.buf / 100;
    var cw = 2, ss = Infinity, pts = [], dots = [], util = 0, losses = 0;
    var wmax = 0, te = 0, K = 0, wreno = 0;                       // CUBIC
    var phase = "startup", bw = 0, stall = 0, cyc = 0, inflight = 2; // BBR
    var GAIN = [1.25, .75, 1, 1, 1, 1, 1, 1];
    for (var t = 0; t < ROUNDS; t++) {
      var w = algo === "bbr" ? inflight : cw;
      var deliv = Math.min(w, P.bdp);
      var lost = w > cap || r() < 1 - Math.pow(1 - P.loss / 100, Math.min(w, cap));
      util += deliv / P.bdp; pts.push([t, w]);
      if (lost) { losses++; dots.push([t, w]); }
      if (algo === "reno") {
        if (lost) { ss = Math.max(cw / 2, 2); cw = ss; }
        else cw = cw < ss ? Math.min(cw * 2, ss === Infinity ? cw * 2 : Math.max(ss, cw + 1)) : cw + 1;
      } else if (algo === "cubic") {
        if (lost) { wmax = cw; cw = Math.max(cw * .7, 2); ss = cw; te = 0; K = Math.cbrt(wmax * .3 / .4); wreno = cw; }
        else if (cw < ss) cw = Math.min(cw * 2, ss === Infinity ? cw * 2 : ss + 1);
        else { te += .1; wreno += .53; cw = Math.max(.4 * Math.pow(te - K, 3) + wmax, wreno, 2); }
      } else {                                                    // BBR：按测到的带宽发，不因随机丢包减速
        var grew = deliv > bw * 1.25; bw = Math.max(bw, deliv);
        if (phase === "startup") { if (!grew) stall++; else stall = 0; inflight = stall >= 3 ? bw * .75 : Math.min(inflight * 2.89, Math.max(bw, 2) * 3); if (stall >= 3) phase = "probe"; }
        else { cyc = (cyc + 1) % 8; inflight = bw * GAIN[cyc]; }
      }
    }
    return { pts: pts, dots: dots, util: util / ROUNDS, losses: losses };
  }
  var cv = el("canvas", { class: "chart", style: "height:240px" }), reveal = 1, anim = null, res = {};
  var stats = el("div", { class: "stats3" }), S = {};
  ALG.forEach(function (a) { S[a[0]] = stat(a[1], "tone-" + a[2]); stats.appendChild(S[a[0]]); });
  function draw() {
    var cap = P.bdp * (1 + P.buf / 100), n = Math.round(ROUNDS * reveal);
    chart(cv, {
      xmax: ROUNDS, ymax: Math.ceil(cap * 1.35 / 10) * 10, xlabel: "时间（单位：RTT）", yticks: [0, P.bdp, Math.round(cap)],
      hlines: [{ y: P.bdp, label: "管道刚好装满（BDP）", color: "acc" }, { y: cap, label: "再多就溢出丢包（BDP + 缓存）", color: "bad" }],
      series: ALG.map(function (a) { var s = res[a[0]]; return { color: a[2], pts: s.pts.slice(0, n), dots: s.dots.filter(function (d) { return d[0] < n; }), hidden: !show[a[0]] }; })
    });
  }
  function run(animate) {
    ALG.forEach(function (a) { res[a[0]] = simulate(a[0]); var s = res[a[0]]; S[a[0]].set(pct(s.util), "带宽利用率 · 丢包 " + s.losses + " 次"); });
    cancelAnimationFrame(anim);
    if (animate) { reveal = 0; var t0 = performance.now(); (function f(now) { reveal = Math.min(1, (now - t0) / 2500); draw(); if (reveal < 1) anim = requestAnimationFrame(f); })(t0); }
    else { reveal = 1; draw(); }
  }
  var sBdp = slider("管道容量 BDP", 20, 200, 10, P.bdp, function (v) { return v + " 包"; }, function (v) { P.bdp = v; run(); });
  var sBuf = slider("交换机缓存", 0, 100, 10, P.buf, function (v) { return v + "% BDP"; }, function (v) { P.buf = v; run(); });
  var sLoss = slider("随机丢包率", 0, 2, .05, P.loss, function (v) { return v.toFixed(2) + "%"; }, function (v) { P.loss = v; run(); });
  var toggles = el("div", { class: "seg multi" });
  ALG.forEach(function (a) {
    var b = el("button", { type: "button", class: "on", style: "--c:var(--" + a[2] + ")" }, [el("i"), a[1]]);
    b.onclick = function () { show[a[0]] = !show[a[0]]; b.classList.toggle("on", show[a[0]]); draw(); };
    toggles.appendChild(b);
  });
  var presets = el("div", { class: "chips" }, [
    btn("有线网络", function () { P.loss = 0; P.buf = 50; sLoss.set(0); sBuf.set(50); run(true); }, "chip"),
    btn("Wi-Fi / 跨洋（随机丢包 1%）", function () { P.loss = 1; P.buf = 50; sLoss.set(1); sBuf.set(50); run(true); }, "chip"),
    btn("缓存很小的交换机", function () { P.loss = 0; P.buf = 10; sLoss.set(0); sBuf.set(10); run(true); }, "chip"),
    btn("换一组随机数", function () { P.seed++; run(true); }, "chip")
  ]);
  root.append(el("div", { class: "sim-controls" }, [toggles, presets]), cv, stats,
    el("div", { class: "sim-controls" }, [sBdp, sBuf, sLoss]),
    note("红点是发生丢包的时刻。<b>Reno</b> 每次丢包窗口砍半，然后每个 RTT 只加 1，形成锯齿；<b>CUBIC</b> 砍得少、恢复快；<b>BBR</b> 按测到的带宽发送，随机丢包不会让它减速。把随机丢包率调到 1% 试试。"));
  onResize(draw); onTheme(draw);
  run(false);
  var played = false; onVisible(root, function (v) { if (v && !played) { played = true; run(true); } });
};

/* ====================================================================
   4. ECMP 哈希冲突（第 6 讲）
   ==================================================================== */
SIMS.ecmp = function (root) {
  var P = { paths: 8, flows: 8, mode: "hash", seed: 3 };
  var svg = sv("svg", { viewBox: "0 0 600 300", class: "sim-svg", role: "img", "aria-label": "Leaf 与 Spine 之间的流量分布" });
  var gLinks = sv("g", {}, svg), gDots = sv("g", {}, svg), gTop = sv("g", {}, svg);
  var assign = [], load = [], dots = [], raf = null, visible = false;
  var sBusy = stat("最忙的路径"), sEff = stat("整体有效带宽"), sSlow = stat("最慢的流");
  var hist = el("canvas", { class: "chart", style: "height:150px" }), histNote = el("p", { class: "sim-note" });
  function spineY(k) { return P.paths === 1 ? 150 : 30 + k * 240 / (P.paths - 1); }
  function layout() {
    var r = rng(P.seed * 7919 + P.flows * 31 + P.paths);
    assign = []; load = new Array(P.paths).fill(0);
    for (var f = 0; f < P.flows; f++) { var p = Math.floor(r() * P.paths); assign.push(p); load[p]++; }
    if (P.mode === "spray") load = load.map(function () { return P.flows / P.paths; });
    gLinks.innerHTML = ""; gTop.innerHTML = ""; gDots.innerHTML = "";
    var maxL = Math.max.apply(null, load);
    for (var k = 0; k < P.paths; k++) {
      var y = spineY(k), L = load[k];
      var tone = P.mode === "spray" ? "good" : L === 0 ? "line" : L === 1 ? "good" : L === 2 ? "warn" : "bad";
      var w = 2 + Math.min(L, 6) * 1.6;
      sv("path", { d: "M90 150 L285 " + y + " L315 " + y + " L510 150", class: "link", style: "stroke:var(--" + tone + ");stroke-width:" + w }, gLinks);
      sv("rect", { x: 280, y: y - 9, width: 40, height: 18, rx: 4, class: "node" }, gTop);
      sv("text", { x: 330, y: y + 4, class: "svg-small", text: P.mode === "spray" ? (L % 1 ? L.toFixed(1) : L) + " 份" : L + " 条" }, gTop);
    }
    sv("text", { x: 300, y: 14, "text-anchor": "middle", class: "svg-small", text: "Spine × " + P.paths }, gTop);
    [[60, "Leaf A"], [540, "Leaf B"]].forEach(function (n) {
      sv("rect", { x: n[0] - 30, y: 115, width: 60, height: 70, rx: 8, class: "node" }, gTop);
      sv("text", { x: n[0], y: 155, "text-anchor": "middle", class: "svg-label", text: n[1] }, gTop);
    });
    dots = [];
    for (var f2 = 0; f2 < P.flows; f2++) for (var j = 0; j < 3; j++) {
      dots.push({ f: f2, t: (j / 3 + f2 * .137) % 1, p: P.mode === "spray" ? (f2 + j) % P.paths : assign[f2],
        c: sv("circle", { r: 4.5, style: "fill:" + hue(f2, P.flows) }, gDots) });
    }
    var busiest = Math.max.apply(null, load), ideal = P.flows / P.paths;
    var eff = P.mode === "spray" ? 1 : Math.min(1, ideal / busiest);
    sBusy.set(P.mode === "spray" ? "均匀" : busiest + " 条流", P.mode === "spray" ? "每条路径负载相同" : "挤在同一条 400G 链路上", P.mode === "spray" || busiest <= Math.ceil(ideal) ? "good" : "bad");
    sEff.set(pct(eff), "所有流跑完的速度 / 理想值", eff > .8 ? "good" : eff > .5 ? "warn" : "bad");
    sSlow.set(P.mode === "spray" ? "全速" : "1/" + busiest + " 速度", "AllReduce 要等最慢的流", P.mode === "spray" || busiest === 1 ? "good" : "bad");
    drawPaths(0);
  }
  function drawPaths(dt) {
    dots.forEach(function (d) {
      var share = P.mode === "spray" ? 1 : 1 / Math.max(1, load[d.p]);
      d.t = (d.t + dt * .35 * share) % 1;
      if (P.mode === "spray" && d.t < dt * .35) d.p = (d.p + 1) % P.paths;
      var y = spineY(d.p), x, yy, t = d.t;
      if (t < .5) { x = 90 + t * 2 * 195; yy = 150 + (y - 150) * t * 2; } else { x = 315 + (t - .5) * 2 * 195; yy = y + (150 - y) * (t - .5) * 2; }
      d.c.setAttribute("cx", x.toFixed(1)); d.c.setAttribute("cy", yy.toFixed(1));
    });
  }
  function loop() {
    var last = performance.now();
    cancelAnimationFrame(raf);
    (function f(now) { if (!visible) return; drawPaths(Math.min(.05, (now - last) / 1000)); last = now; raf = requestAnimationFrame(f); })(last);
  }
  function histogram() {
    var r = rng(99 + P.paths * 13 + P.flows), N = 2000, cnt = {}, effSum = 0;
    for (var n = 0; n < N; n++) {
      var l = new Array(P.paths).fill(0);
      for (var f = 0; f < P.flows; f++) l[Math.floor(r() * P.paths)]++;
      var b = Math.max.apply(null, l); cnt[b] = (cnt[b] || 0) + 1; effSum += Math.min(1, P.flows / P.paths / b);
    }
    var keys = Object.keys(cnt).map(Number).sort(function (a, b) { return a - b; });
    bars(hist, { ymax: Math.max.apply(null, keys.map(function (k) { return cnt[k]; })) / N * 1.15,
      fmt: function (v) { return pct(v); },
      items: keys.map(function (k) { return { label: "最忙 " + k + " 条", value: cnt[k] / N, color: k <= Math.ceil(P.flows / P.paths) ? "good" : k === Math.ceil(P.flows / P.paths) + 1 ? "warn" : "bad" }; }) });
    histNote.innerHTML = "把哈希重复 2000 次的统计：平均有效带宽只有理想值的 <b>" + pct(effSum / N) + "</b>。按包喷洒能做到 100%，代价是包会乱序，需要网卡支持重排（第 12 讲）。";
  }
  var ctr = el("div", { class: "sim-controls" }, [
    seg([["hash", "按流哈希（传统 ECMP）"], ["spray", "按包喷洒"]], P.mode, function (v) { P.mode = v; layout(); }),
    btn("换一组哈希结果", function () { P.seed++; layout(); }, "primary")
  ]);
  var ctr2 = el("div", { class: "sim-controls" }, [
    slider("等价路径（Spine 数）", 2, 16, 1, P.paths, String, function (v) { P.paths = v; layout(); histogram(); }),
    slider("同时在跑的大流", 1, 32, 1, P.flows, String, function (v) { P.flows = v; layout(); histogram(); })
  ]);
  root.append(ctr, svg, el("div", { class: "stats3" }, [sBusy, sEff, sSlow]), ctr2,
    el("h5", { text: "运气有多重要？" }), hist, histNote);
  layout(); histogram();
  onResize(histogram); onTheme(histogram);
  onVisible(root, function (v) { visible = v; if (v) loop(); });
};

/* ====================================================================
   5. Ring AllReduce（第 8 讲）
   ==================================================================== */
SIMS.ring = function (root) {
  var N = 4, step = 0, hist = [], timer = null;
  var svg = sv("svg", { class: "sim-svg", role: "img", "aria-label": "每张 GPU 上各块梯度的累加情况" });
  var title = el("h4", { class: "sim-step" }), desc = el("p", { class: "sim-desc" });
  var sStep = stat("进度"), sSent = stat("每张卡已发送"), sDone = stat("已凑齐的块");
  var cmp = el("canvas", { class: "chart", style: "height:190px" });
  function init() {
    // state[r][c] = 这块里已经加进了哪些 GPU 的贡献（用位图表示）
    var s = []; for (var r = 0; r < N; r++) { s.push([]); for (var c = 0; c < N; c++) s[r].push(1 << r); }
    hist = [s]; step = 0; render(null);
  }
  function total() { return 2 * (N - 1); }
  function moves(k) {   // 第 k 步（从 0 开始）每张卡发哪一块
    var m = [];
    for (var r = 0; r < N; r++) m.push({ from: r, to: (r + 1) % N, c: k < N - 1 ? ((r - k) % N + N) % N : ((r + 1 - (k - N + 1)) % N + N) % N });
    return m;
  }
  function apply(s, k) {
    var ns = s.map(function (row) { return row.slice(); }), full = (1 << N) - 1;
    moves(k).forEach(function (m) { ns[m.to][m.c] = k < N - 1 ? ns[m.to][m.c] | s[m.from][m.c] : s[m.from][m.c]; });
    return ns;
  }
  var CW, CH = 34, X0 = 96, Y0 = 34;
  function cellX(c) { return X0 + c * (CW + 6); }
  function rowY(r) { return Y0 + r * (CH + 14); }
  function render(mv) {
    var s = hist[step], full = (1 << N) - 1;
    CW = Math.min(64, (560 - X0 - 50) / N - 6);
    var H = Y0 + N * (CH + 14) + 10, W = X0 + N * (CW + 6) + 60;
    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    svg.innerHTML = "";
    for (var c = 0; c < N; c++) sv("text", { x: cellX(c) + CW / 2, y: 20, "text-anchor": "middle", class: "svg-small", text: "第 " + c + " 块" }, svg);
    for (var r = 0; r < N; r++) {
      sv("text", { x: 10, y: rowY(r) + CH / 2 + 5, class: "svg-label", text: "GPU " + r, style: "fill:" + hue(r, N) }, svg);
      for (c = 0; c < N; c++) {
        var g = sv("g", {}, svg), x = cellX(c), y = rowY(r), v = s[r][c], isFull = v === full;
        sv("rect", { x: x, y: y, width: CW, height: CH, rx: 5, class: "cell" + (isFull ? " full" : "") }, g);
        var have = []; for (var k = 0; k < N; k++) if (v & (1 << k)) have.push(k);
        var sw = (CW - 8) / N;
        have.forEach(function (k) { sv("rect", { x: x + 4 + k * sw, y: y + 5, width: Math.max(1, sw - 1), height: CH - 10, rx: 2, style: "fill:" + hue(k, N) }, g); });
        if (isFull) sv("text", { x: x + CW - 6, y: y + 13, "text-anchor": "end", class: "svg-check", text: "✓" }, g);
      }
    }
    // 右侧的环：r → r+1，最后一张回到 GPU 0
    var rx = X0 + N * (CW + 6) + 8;
    for (r = 0; r < N; r++) {
      var y1 = rowY(r) + CH / 2, y2 = rowY((r + 1) % N) + CH / 2, last = r === N - 1;
      var d = last ? "M" + rx + " " + y1 + " C" + (rx + 44) + " " + y1 + " " + (rx + 44) + " " + y2 + " " + rx + " " + y2
                   : "M" + rx + " " + y1 + " C" + (rx + 18) + " " + y1 + " " + (rx + 18) + " " + y2 + " " + rx + " " + y2;
      sv("path", { d: d, class: "ring-arc" + (mv ? " on" : ""), "marker-end": "" }, svg);
    }
    if (mv) mv.forEach(function (m) {   // 本步传输的块：从源格子飞到目标格子
      var x = cellX(m.c), y1 = rowY(m.from), y2 = rowY(m.to);
      sv("rect", { x: x - 2, y: y2 - 2, width: CW + 4, height: CH + 4, rx: 7, class: "cell-target" }, svg);
      var chip = sv("rect", { x: x + CW * .2, y: y1 + 6, width: CW * .6, height: CH - 12, rx: 4, class: "chip-fly", style: "fill:" + hue(m.from, N) }, svg);
      var a = chip.animate ? chip.animate([{ transform: "translate(0,0)" }, { transform: "translate(0," + (y2 - y1) + "px)" }], { duration: 700, easing: "ease-in-out", fill: "forwards" }) : null;
      if (a) a.onfinish = function () { chip.remove(); };
    });
    var k = step, rs = k <= N - 1, nFull = 0;
    s.forEach(function (row) { row.forEach(function (v) { if (v === full) nFull++; }); });
    title.textContent = k === 0 ? "初始：每张 GPU 各有一份自己的梯度，切成 " + N + " 块" :
      k <= N - 1 ? "阶段一 Reduce-Scatter · 第 " + k + " 步" : "阶段二 All-Gather · 第 " + (k - N + 1) + " 步";
    desc.innerHTML = k === 0 ? "每个格子里的色条表示「这块已经加进了哪几张卡的梯度」。目标：每张卡的每一块都集齐全部 " + N + " 种颜色。" :
      k < N - 1 ? "每张卡把一块发给右手边的邻居，邻居<b>累加</b>进自己的同一块。每一步所有链路都在同时工作，没有谁闲着。" :
      k === N - 1 ? "Reduce-Scatter 结束：每张卡都恰好有<b>一块</b>是全体之和（带 ✓）。接下来只需要把这些完整的块传一圈。" :
      k < total() ? "每张卡把已经凑齐的块发给邻居，邻居<b>直接覆盖</b>，不用再算。" :
      "完成：每张卡都拿到了全部 " + N + " 块的总和。每张卡一共发送了 2(N−1)=" + total() + " 块，每块是 1/" + N + " 份梯度。";
    sStep.set(k + " / " + total(), rs ? "Reduce-Scatter" : "All-Gather");
    sSent.set((k / N).toFixed(2) + " 份", "共需 " + (total() / N).toFixed(2) + " 份梯度");
    sDone.set(nFull + " / " + N * N, nFull === N * N ? "全部完成" : "");
    prev.disabled = k === 0; next.disabled = k === total();
  }
  function go(d) {
    if (d > 0 && step < total()) { if (hist.length <= step + 1) hist.push(apply(hist[step], step)); var mv = moves(step); step++; render(mv); }
    else if (d < 0 && step > 0) { step--; render(null); }
  }
  function stop() { clearInterval(timer); timer = null; play.textContent = "自动播放"; }
  var prev = btn("上一步", function () { stop(); go(-1); }), next = btn("下一步", function () { stop(); go(1); }, "primary");
  var play = btn("自动播放", function () { if (timer) return stop(); if (step === total()) init(); play.textContent = "暂停"; timer = setInterval(function () { if (step < total()) go(1); else stop(); }, 1300); });
  function drawCmp() {
    var pts1 = [], pts2 = [];
    for (var n = 2; n <= 16; n++) { pts1.push([n, 2 * (n - 1) / n]); pts2.push([n, 2 * (n - 1)]); }
    chart(cmp, { xmin: 2, xmax: 16, ymax: 30, xlabel: "GPU 数量", yticks: [0, 10, 20, 30], series: [{ color: "c1", pts: pts1, width: 2.5 }, { color: "bad", pts: pts2, dash: [6, 4] }] });
  }
  root.append(el("div", { class: "sim-controls" }, [prev, next, play,
    slider("GPU 数量", 3, 8, 1, N, String, function (v) { stop(); N = v; init(); })]),
    title, svg, desc, el("div", { class: "stats3" }, [sStep, sSent, sDone]),
    el("h5", { text: "为什么用环：最忙的那张卡要收发多少数据" }), cmp,
    legend([["c1", "Ring AllReduce：每张卡约 2 份，几乎不随规模增长"], ["bad", "集中汇总到一台（参数服务器）：中心节点 2(N−1) 份", true]]));
  init(); drawCmp(); onResize(drawCmp); onTheme(drawCmp);
};

/* ====================================================================
   6. Incast：直接丢包 / PFC / ECN（第 10 讲）—— 与 labs/l10/incast.py 同一模型
   ==================================================================== */
SIMS.incast = function (root) {
  var P = { mode: "pfc", n: 4, speed: 4 };
  var UP_RATE = 8, D_BUF = 50, XOFF = 40, XON = 20, ECN_K = 10, U_CAP = 400, VICTIM = .5;
  var st, raf = null, visible = false, hist = [];
  function reset() {
    st = { t: 0, rates: new Array(P.n).fill(1), credit: new Array(P.n + 1).fill(0), uq: [], d1: [], d2: 0, paused: false,
           r1: 0, r2: 0, drop: 0, pause: 0, w1: [], w2: [], flash: 0 };
    hist = [];
  }
  function tick() {
    var s = st, all = s.rates.concat([VICTIM]);
    for (var i = 0; i < all.length; i++) {
      s.credit[i] += all[i];
      while (s.credit[i] >= 1 && s.uq.length < U_CAP) { s.uq.push(i === P.n ? -1 : i); s.credit[i] -= 1; }
    }
    if (s.paused) s.pause++;
    else for (var k = 0; k < UP_RATE && s.uq.length; k++) {
      var src = s.uq.shift();
      if (src < 0) s.d2++;
      else if (s.d1.length >= D_BUF) { s.drop++; s.flash = 12; }
      else s.d1.push([src, P.mode === "ecn" && s.d1.length > ECN_K]);
    }
    var o1 = 0, o2 = 0;
    if (s.d1.length) { var p = s.d1.shift(); o1 = 1; s.r1++; if (p[1]) s.rates[p[0]] = Math.max(.05, s.rates[p[0]] * .5); }
    if (s.d2) { s.d2--; o2 = 1; s.r2++; }
    if (P.mode === "ecn") s.rates = s.rates.map(function (r) { return Math.min(1, r + .002); });
    if (P.mode !== "lossy") { if (s.d1.length >= XOFF) s.paused = true; else if (s.d1.length <= XON) s.paused = false; }
    s.w1.push(o1); s.w2.push(o2); if (s.w1.length > 100) { s.w1.shift(); s.w2.shift(); }
    s.t++;
    if (s.t % 10 === 0) { hist.push([s.t, avg(s.w1), avg(s.w2)]); if (hist.length > 300) hist.shift(); }
    if (s.flash) s.flash--;
  }
  function avg(a) { var x = 0; for (var i = 0; i < a.length; i++) x += a[i]; return a.length ? x / a.length : 0; }
  var svg = sv("svg", { viewBox: "0 0 600 250", class: "sim-svg", role: "img", "aria-label": "多对一拥塞的拓扑与队列" });
  var cv = el("canvas", { class: "chart", style: "height:170px" });
  var sR1 = stat("R1 吞吐"), sR2 = stat("无辜流量 → R2"), sDrop = stat("丢包"), sPause = stat("上游被暂停");
  var G = {};
  function build() {
    svg.innerHTML = "";
    var n = P.n, ys = [];
    for (var i = 0; i <= n; i++) ys.push(22 + i * 196 / n);
    G.rate = [];
    ys.forEach(function (y, i) {
      var victim = i === n;
      sv("line", { x1: 52, y1: y, x2: 170, y2: 125, class: "wire" }, svg);
      sv("circle", { cx: 40, cy: y, r: 12, style: "fill:" + (victim ? "var(--c5)" : "var(--c1)") }, svg);
      sv("text", { x: 40, y: y + 4, "text-anchor": "middle", class: "svg-on", text: victim ? "V" : String(i + 1) }, svg);
      if (!victim) { sv("rect", { x: 22, y: y + 15, width: 36, height: 4, rx: 2, class: "track" }, svg); G.rate.push(sv("rect", { x: 22, y: y + 15, width: 36, height: 4, rx: 2, style: "fill:var(--c1)" }, svg)); }
    });
    sv("text", { x: 4, y: 248, class: "svg-small", text: "发送方（条形 = 当前发送速率；V = 无辜流量，只发给 R2）" }, svg);
    // 交换机 U 与共享队列
    sv("rect", { x: 170, y: 85, width: 70, height: 80, rx: 8, class: "node" }, svg);
    sv("text", { x: 205, y: 80, "text-anchor": "middle", class: "svg-label", text: "交换机 U" }, svg);
    sv("rect", { x: 186, y: 95, width: 38, height: 60, rx: 3, class: "track" }, svg);
    G.uq = sv("rect", { x: 186, y: 155, width: 38, height: 0, rx: 3, style: "fill:var(--c2)" }, svg);
    G.link = sv("line", { x1: 240, y1: 125, x2: 360, y2: 125, class: "wire thick" }, svg);
    G.pause = sv("g", {}, svg);
    sv("rect", { x: 262, y: 104, width: 76, height: 22, rx: 11, style: "fill:var(--bad)" }, G.pause);
    sv("text", { x: 300, y: 119, "text-anchor": "middle", class: "svg-on", text: "PAUSE" }, G.pause);
    // 交换机 D 与通往 R1 的队列
    sv("rect", { x: 360, y: 60, width: 90, height: 130, rx: 8, class: "node" }, svg);
    sv("text", { x: 405, y: 55, "text-anchor": "middle", class: "svg-label", text: "交换机 D" }, svg);
    sv("rect", { x: 380, y: 72, width: 26, height: 100, rx: 3, class: "track" }, svg);
    G.dq = sv("rect", { x: 380, y: 172, width: 26, height: 0, rx: 3, style: "fill:var(--c1)" }, svg);
    [[ECN_K, "ECN"], [XON, "XON"], [XOFF, "XOFF"]].forEach(function (m) {
      var y = 172 - m[0] / D_BUF * 100;
      G[m[1]] = sv("g", {}, svg);
      sv("line", { x1: 376, y1: y, x2: 410, y2: y, class: "mark" }, G[m[1]]);
      sv("text", { x: 413, y: y + 4, class: "svg-tiny", text: m[1] }, G[m[1]]);
    });
    G.drop = sv("text", { x: 405, y: 210, "text-anchor": "middle", class: "svg-bad", text: "" }, svg);
    sv("line", { x1: 450, y1: 100, x2: 540, y2: 80, class: "wire" }, svg);
    sv("line", { x1: 450, y1: 150, x2: 540, y2: 170, class: "wire" }, svg);
    [[80, "R1", "c1"], [170, "R2", "c5"]].forEach(function (r) {
      sv("rect", { x: 540, y: r[0] - 18, width: 46, height: 36, rx: 7, class: "node" }, svg);
      sv("text", { x: 563, y: r[0] + 5, "text-anchor": "middle", class: "svg-label", text: r[1], style: "fill:var(--" + r[2] + ")" }, svg);
    });
  }
  function paint() {
    var s = st;
    G.uq.setAttribute("height", (Math.min(1, s.uq.length / U_CAP) * 60).toFixed(1)); G.uq.setAttribute("y", (155 - Math.min(1, s.uq.length / U_CAP) * 60).toFixed(1));
    var h = s.d1.length / D_BUF * 100; G.dq.setAttribute("height", h.toFixed(1)); G.dq.setAttribute("y", (172 - h).toFixed(1));
    G.dq.style.fill = s.d1.length >= D_BUF - 1 ? "var(--bad)" : "var(--c1)";
    G.rate.forEach(function (r, i) { r.setAttribute("width", (36 * s.rates[i]).toFixed(1)); });
    G.pause.style.display = s.paused ? "" : "none";
    G.link.style.stroke = s.paused ? "var(--bad)" : "";
    G.ECN.style.display = P.mode === "ecn" ? "" : "none";
    G.XON.style.display = G.XOFF.style.display = P.mode === "lossy" ? "none" : "";
    G.drop.textContent = s.flash ? "队列满，丢包！" : "";
    var T = Math.max(1, s.t);
    sR1.set((s.r1 / T).toFixed(2), "上限 1.00 包/时间片", s.r1 / T > .95 ? "good" : "warn");
    sR2.set((s.r2 / T).toFixed(2), "它只想要 0.50", s.r2 / T > .45 ? "good" : "bad");
    sDrop.set(String(s.drop), "个包", s.drop ? "bad" : "good");
    sPause.set(pct(s.pause / T), "时间里 U 不能发", s.pause / T > .3 ? "bad" : "good");
    chart(cv, { xmin: hist.length ? hist[0][0] : 0, xmax: Math.max(hist.length ? hist[hist.length - 1][0] : 1, 1), ymax: 1, xlabel: "时间", yticks: [0, .5, 1], yfmt: function (v) { return v.toFixed(1); },
      xfmt: function () { return ""; },
      series: [{ color: "c1", pts: hist.map(function (p) { return [p[0], p[1]]; }) }, { color: "c5", pts: hist.map(function (p) { return [p[0], p[2]]; }) }] });
  }
  function loop() {
    cancelAnimationFrame(raf);
    (function f() { if (!visible || paused) return; for (var i = 0; i < P.speed; i++) tick(); paint(); raf = requestAnimationFrame(f); })();
  }
  var paused = false, pb = btn("暂停", function () { paused = !paused; pb.textContent = paused ? "继续" : "暂停"; if (!paused) loop(); });
  var desc = el("p", { class: "sim-note" });
  var TEXT = {
    lossy: "<b>普通以太网</b>：队列满了就丢。R1 吞吐不受影响，但大量丢包会让 RDMA 频繁重传（第 9 讲），训练变慢。",
    pfc: "<b>只开 PFC</b>：队列快满时让上游 U 暂停。不丢包了，可 U 一停，<b>和 R1 毫无关系的无辜流量也被堵住</b>——这就是 PFC 的拥塞扩散。",
    ecn: "<b>ECN + PFC 兜底</b>：队列超过 ECN 线就给包打标记，发送方收到后减速。队列维持在低位，几乎不触发 PFC，无辜流量也不受影响。代价是 R1 吞吐略低一点。"
  };
  function restart() { reset(); build(); paint(); desc.innerHTML = TEXT[P.mode]; if (paused) { paused = false; pb.textContent = "暂停"; } loop(); }
  root.append(el("div", { class: "sim-controls" }, [
    seg([["lossy", "直接丢包"], ["pfc", "PFC"], ["ecn", "ECN + PFC"]], P.mode, function (v) { P.mode = v; restart(); }),
    pb, btn("重新开始", restart)]), desc, svg,
    el("div", { class: "stats4" }, [sR1, sR2, sDrop, sPause]), cv,
    legend([["c1", "R1（被多打一的接收方）吞吐"], ["c5", "R2（无辜流量）吞吐"]]),
    el("div", { class: "sim-controls" }, [
      slider("同时发给 R1 的发送方", 2, 8, 1, P.n, String, function (v) { P.n = v; restart(); }),
      slider("模拟速度", 1, 20, 1, P.speed, function (v) { return v + "×"; }, function (v) { P.speed = v; })]));
  reset(); build(); paint(); desc.innerHTML = TEXT[P.mode];
  onTheme(paint);
  onVisible(root, function (v) { visible = v; if (v) loop(); });
};

/* ====================================================================
   7. 队头阻塞：TCP（HTTP/2）vs QUIC（HTTP/3）（第 36 讲）
   ==================================================================== */
SIMS.hol = function (root) {
  var S = 4, PER = 12, TX = 1, OWD = 8, RTT = 22, lost = { 5: 1 }, t = 0, raf = null, end = 0;
  var NAMES = ["文件 A", "文件 B", "文件 C", "文件 D"];
  function arrive(i) { return i * TX + OWD + (lost[i] ? RTT : 0); }
  function readyTimes(quic) {
    var r = [], tcp = 0, q = [0, 0, 0, 0];
    for (var i = 0; i < S * PER; i++) {
      var a = arrive(i), s = i % S;
      tcp = Math.max(tcp, a); q[s] = Math.max(q[s], a);
      r.push(quic ? q[s] : tcp);
    }
    return r;
  }
  function panel(label) {
    var grid = el("div", { class: "hol-grid" }), cells = [];
    for (var s = 0; s < S; s++) {
      grid.appendChild(el("span", { class: "hol-name", text: NAMES[s], style: "color:" + hue(s, S) }));
      for (var j = 0; j < PER; j++) {
        var i = j * S + s;
        var c = el("button", { type: "button", class: "hol-c", style: "--c:" + hue(s, S), "aria-label": NAMES[s] + " 第 " + (j + 1) + " 个包", "data-i": i });
        c.onclick = (function (idx) { return function () { if (lost[idx]) delete lost[idx]; else lost[idx] = 1; replay(); }; })(i);
        cells[i] = c; grid.appendChild(c);
      }
    }
    var cnt = el("span", { class: "hol-count" });
    return { node: el("div", { class: "hol-panel" }, [el("div", { class: "hol-head" }, [el("b", { text: label }), cnt]), grid]), cells: cells, cnt: cnt };
  }
  var A = panel("TCP（HTTP/2）：整条连接按顺序交付"), B = panel("QUIC（HTTP/3）：每个流各自按顺序");
  var rt = { tcp: [], quic: [] }, clock = el("span", { class: "hol-clock" });
  function paint() {
    [[A, rt.tcp], [B, rt.quic]].forEach(function (pr) {
      var P = pr[0], R = pr[1], wait = 0;
      for (var i = 0; i < S * PER; i++) {
        var a = arrive(i), c = P.cells[i], state;
        if (t >= R[i]) state = "done";
        else if (t >= a) { state = "wait"; wait++; }
        else if (lost[i] && t >= i * TX + OWD) state = "lost";
        else state = t >= i * TX ? "fly" : "";
        c.className = "hol-c " + state;
      }
      P.cnt.textContent = wait ? "已到达但被卡住：" + wait + " 个包" : "";
      P.cnt.classList.toggle("bad", wait > 0);
    });
    clock.textContent = "t = " + Math.min(t, end).toFixed(0) + " ms";
  }
  function replay() {
    rt.tcp = readyTimes(false); rt.quic = readyTimes(true);
    end = Math.max.apply(null, rt.tcp) + 2; t = 0;
    cancelAnimationFrame(raf);
    var t0 = performance.now();
    (function f(now) { t = (now - t0) / 1000 * 14; paint(); if (t < end) raf = requestAnimationFrame(f); })(t0);
    stats();
  }
  // 统计：与 labs/l36/hol.py 相同的模型，800 个包
  var cv = el("canvas", { class: "chart", style: "height:150px" }), lossPct = 1, sN = el("p", { class: "sim-note" });
  function model(loss, quic) {     // 随机性很大，取 60 次的平均
    var total = 0, R = 60;
    for (var k = 0; k < R; k++) {
      var r = rng(12345 + k * 7), tcp = 0, q = [0, 0, 0, 0], w = 0, n = 800;
      for (var i = 0; i < n; i++) {
        var a = i * .1 + 20 + (r() < loss ? 40 : 0), s = i % 4;
        tcp = Math.max(tcp, a); q[s] = Math.max(q[s], a);
        w += (quic ? q[s] : tcp) - a;
      }
      total += w / n;
    }
    return total / R;
  }
  function stats() {
    var a = model(lossPct / 100, false), b = model(lossPct / 100, true);
    bars(cv, { ymax: Math.max(a, b, 1) * 1.2, fmt: function (v) { return v.toFixed(2) + " ms"; },
      items: [{ label: "TCP 平均额外等待", value: a, color: "bad" }, { label: "QUIC 平均额外等待", value: b, color: "good" }] });
    sN.innerHTML = "按第 36 讲脚本的参数（单程 20 ms、重传多等 40 ms、4 个流交错各 200 个包，随机 60 次取平均）算：丢包率 " + lossPct.toFixed(1) + "% 时，TCP 的包平均要多等 <b>" + a.toFixed(2) + " ms</b>，QUIC 只要 <b>" + b.toFixed(2) + " ms</b>。";
  }
  root.append(el("div", { class: "sim-controls" }, [
    btn("重新播放", replay, "primary"),
    btn("随机丢一个包", function () { lost = {}; lost[4 + Math.floor(Math.random() * 20)] = 1; replay(); }),
    btn("不丢包", function () { lost = {}; replay(); }), clock]),
    note("点任意格子可以设置或取消「这个包丢了」。红色 ✕ 是丢失后等待重传的包；<b>带斜纹的格子已经到达，却因为前面有包没到而不能交给应用</b>——这就是队头阻塞。"),
    A.node, B.node,
    legend([["c1", "已交给应用"], ["mute", "已到达、在等前面的包"], ["bad", "丢失，等待重传"]]),
    el("h5", { text: "丢包越多，差距越大" }),
    el("div", { class: "sim-controls" }, [slider("丢包率", 0, 5, .1, lossPct, function (v) { return v.toFixed(1) + "%"; }, function (v) { lossPct = v; stats(); })]),
    cv, sN);
  onResize(stats); onTheme(stats);
  replay();
  var played = false; onVisible(root, function (v) { if (v && !played) { played = true; replay(); } });
};

/* ---------- 启动：滚动到附近时才初始化 ---------- */
function boot() {
  document.querySelectorAll(".sim[data-sim]").forEach(function (node) {
    var name = node.dataset.sim, done = false;
    if (!SIMS[name]) return;
    function start() {
      if (done) return; done = true;
      try { SIMS[name](node); node.classList.add("ready"); }
      catch (e) { node.appendChild(el("p", { class: "sim-note", text: "这个实验在你的浏览器里没能加载：" + e.message })); }
    }
    if ("IntersectionObserver" in window) {
      var io = new IntersectionObserver(function (es) { if (es[0].isIntersecting) { io.disconnect(); start(); } }, { rootMargin: "400px" });
      io.observe(node);
    } else start();
  });
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
