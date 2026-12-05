(function(){
var P=document.body.dataset.prefix||"";
document.querySelector(".menu").onclick=function(){document.body.classList.toggle("nav")};
document.querySelectorAll(".copy").forEach(function(b){b.onclick=function(){
  var t=b.parentNode.querySelector("code").innerText;
  try{navigator.clipboard.writeText(t).then(function(){b.textContent="已复制";setTimeout(function(){b.textContent="复制"},1200)})}catch(e){}}});
var cur=document.querySelector(".side a[aria-current]");if(cur)cur.scrollIntoView({block:"center"});
if(window.mermaid){var dark=matchMedia("(prefers-color-scheme: dark)").matches;
  mermaid.initialize({startOnLoad:true,theme:dark?"dark":"neutral",securityLevel:"strict"});}
var data=null,q=document.getElementById("q"),box=document.getElementById("results"),sel=-1;
function load(cb){if(data)return cb();fetch(P+"search.json").then(function(r){return r.json()}).then(function(d){data=d;cb()}).catch(function(){})}
function esc(s){return s.replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function run(){var v=q.value.trim().toLowerCase();if(!v){box.hidden=true;return}
  var terms=v.split(/\s+/),out=[];
  data.forEach(function(d){var t=d.t.toLowerCase(),x=d.x.toLowerCase(),s=0,pos=-1;
    for(var i=0;i<terms.length;i++){var k=terms[i],a=t.indexOf(k),b=x.indexOf(k);if(a<0&&b<0)return;
      s+=(a>=0?50:0);var c=0,j=-1;while((j=x.indexOf(k,j+1))>=0&&c<30)c++;s+=c;if(pos<0)pos=b}
    out.push({d:d,s:s,p:pos})});
  out.sort(function(a,b){return b.s-a.s});
  box.innerHTML=out.slice(0,12).map(function(o){var x=o.d.x,st=Math.max(0,o.p-30),snip=x.slice(st,st+110);
    var h=esc(snip);terms.forEach(function(k){h=h.replace(new RegExp(k.replace(/[.*+?^${}()|[\]\\]/g,"\\$&"),"gi"),function(m){return"<mark>"+m+"</mark>"})});
    return '<a href="'+P+o.d.u+'">'+esc(o.d.t)+'<small>'+(o.d.p?esc(o.d.p)+" · ":"")+(st?"…":"")+h+'…</small></a>'}).join("")||'<a>没有找到匹配内容</a>';
  box.hidden=false;sel=-1}
q.addEventListener("input",function(){load(run)});
q.addEventListener("focus",function(){if(q.value)load(run)});
q.addEventListener("keydown",function(e){var it=box.querySelectorAll("a[href]");if(!it.length)return;
  if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();sel=(sel+(e.key==="ArrowDown"?1:-1)+it.length)%it.length;
    it.forEach(function(a,i){a.classList.toggle("on",i===sel)});it[sel].scrollIntoView({block:"nearest"})}
  else if(e.key==="Enter"){location.href=it[Math.max(sel,0)].href}else if(e.key==="Escape"){box.hidden=true}});
document.addEventListener("click",function(e){if(!e.target.closest(".search"))box.hidden=true;
  if(!e.target.closest(".side,.menu"))document.body.classList.remove("nav")});
document.addEventListener("keydown",function(e){if(e.key==="/"&&document.activeElement!==q){e.preventDefault();q.focus()}});
})();
