(function(){
var P=document.body.dataset.prefix||"";
var KEY="aienet-done-v1",TASKS="aienet-tasks-v1";
function load(k,d){try{var v=localStorage.getItem(k);return v?JSON.parse(v):d}catch(e){return d}}
function save(k,v){try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}}

/* 目录抽屉 */
document.querySelector(".menu").onclick=function(e){e.stopPropagation();document.body.classList.toggle("nav")};
var cur=document.querySelector(".side a[aria-current]");if(cur)cur.scrollIntoView({block:"center"});

/* 复制代码 */
document.querySelectorAll(".copy").forEach(function(b){b.onclick=function(){
  var t=b.parentNode.querySelector("code").innerText;
  try{navigator.clipboard.writeText(t).then(function(){b.textContent="已复制";setTimeout(function(){b.textContent="复制"},1200)})}catch(e){}}});

/* 图表 */
if(window.mermaid){var dark=matchMedia("(prefers-color-scheme: dark)").matches;
  mermaid.initialize({startOnLoad:true,theme:dark?"dark":"neutral",securityLevel:"strict",fontFamily:"inherit"});}

/* 学习进度 */
var done=load(KEY,{});
function paint(){
  document.querySelectorAll(".side .lec").forEach(function(a){a.classList.toggle("done",!!done[a.dataset.n])});
  document.querySelectorAll(".side .pc").forEach(function(s){var ns=s.dataset.part.split(","),c=0;
    ns.forEach(function(n){if(done[n])c++});s.textContent=c?c+"/"+ns.length:""});
  var b=document.querySelector(".done-btn");
  if(b){var on=!!done[b.dataset.n];b.classList.toggle("on",on);b.textContent=on?"✓ 已完成（点击取消）":"标记本讲已完成"}
  var card=document.querySelector(".progress-card");
  if(card){var c=Object.keys(done).length;if(!c){card.hidden=true;return}
    card.hidden=false;card.querySelector(".pbar i").style.width=(c/55*100)+"%";
    fetch(P+"lectures.json").then(function(r){return r.json()}).then(function(L){
      var next=null;for(var n=1;n<=55;n++){if(!done[n]){next=n;break}}
      card.querySelector(".ptext").innerHTML="已完成 <b>"+c+"</b> / 55 讲。"+(next?'继续学习：<a href="'+P+L[next].u+'">第 '+next+" 讲 · "+L[next].t+"</a>":"全部完成，去做毕业项目吧！")}).catch(function(){})}
}
var btn=document.querySelector(".done-btn");
if(btn)btn.onclick=function(){var n=btn.dataset.n;if(done[n])delete done[n];else done[n]=Date.now();save(KEY,done);paint()};
paint();

/* 完成标准的勾选框：按页面记住 */
var tasks=load(TASKS,{}),page=location.pathname.replace(/.*\/docs\//,"");
document.querySelectorAll("li.task input").forEach(function(c,i){var id=page+"#"+i;
  if(tasks[id])c.checked=true;c.onchange=function(){if(c.checked)tasks[id]=1;else delete tasks[id];save(TASKS,tasks)}});

/* 阅读进度条、回到顶部、本讲目录高亮 */
var bar=document.querySelector(".readbar"),top=document.querySelector(".totop"),
    links=[].slice.call(document.querySelectorAll(".rail-in a")),heads=links.map(function(a){return document.getElementById(a.hash.slice(1))});
function onScroll(){var h=document.documentElement,max=h.scrollHeight-h.clientHeight;
  bar.style.width=(max>0?h.scrollTop/max*100:0)+"%";top.hidden=h.scrollTop<800;
  var k=-1;heads.forEach(function(e,i){if(e&&e.getBoundingClientRect().top<120)k=i});
  links.forEach(function(a,i){a.classList.toggle("on",i===k)})}
addEventListener("scroll",onScroll,{passive:true});onScroll();
top.onclick=function(){scrollTo({top:0,behavior:"smooth"})};
document.querySelectorAll(".toc-inline a").forEach(function(a){a.onclick=function(){a.closest("details").open=false}});

/* 搜索 */
var data=null,q=document.getElementById("q"),box=document.getElementById("results"),sel=-1;
function get(cb){if(data)return cb();fetch(P+"search.json").then(function(r){return r.json()}).then(function(d){data=d;cb()}).catch(function(){})}
function esc(s){return s.replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function run(){var v=q.value.trim().toLowerCase();if(!v){box.hidden=true;return}
  var terms=v.split(/\s+/),out=[];
  data.forEach(function(d){var t=d.t.toLowerCase(),x=d.x.toLowerCase(),s=0,pos=-1;
    for(var i=0;i<terms.length;i++){var k=terms[i],a=t.indexOf(k),b=x.indexOf(k);if(a<0&&b<0)return;
      s+=(a>=0?50:0);var c=0,j=-1;while((j=x.indexOf(k,j+1))>=0&&c<30)c++;s+=c;if(pos<0)pos=b}
    out.push({d:d,s:s,p:pos})});
  out.sort(function(a,b){return b.s-a.s});
  box.innerHTML=out.slice(0,12).map(function(o){var x=o.d.x,st=Math.max(0,o.p-30),snip=x.slice(st,st+100);
    var h=esc(snip);terms.forEach(function(k){h=h.replace(new RegExp(esc(k).replace(/[.*+?^${}()|[\]\\]/g,"\\$&"),"gi"),function(m){return"<mark>"+m+"</mark>"})});
    return '<a href="'+P+o.d.u+'">'+esc(o.d.t)+'<small>'+(o.d.p?esc(o.d.p)+" · ":"")+(st?"…":"")+h+'…</small></a>'}).join("")||'<a>没有找到匹配内容，换个关键词试试</a>';
  box.hidden=false;sel=-1}
q.addEventListener("input",function(){get(run)});
q.addEventListener("focus",function(){if(q.value)get(run)});
q.addEventListener("keydown",function(e){var it=box.querySelectorAll("a[href]");if(!it.length)return;
  if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();sel=(sel+(e.key==="ArrowDown"?1:-1)+it.length)%it.length;
    it.forEach(function(a,i){a.classList.toggle("on",i===sel)});it[sel].scrollIntoView({block:"nearest"})}
  else if(e.key==="Enter"){location.href=it[Math.max(sel,0)].href}else if(e.key==="Escape"){box.hidden=true}});
document.addEventListener("click",function(e){if(!e.target.closest(".search"))box.hidden=true;
  if(!e.target.closest(".side,.menu"))document.body.classList.remove("nav")});
document.addEventListener("keydown",function(e){if(e.key==="/"&&document.activeElement!==q){e.preventDefault();q.focus()}});
})();
