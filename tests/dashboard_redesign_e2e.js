"use strict";


const http=require("node:http"),fs=require("node:fs"),path=require("node:path"),assert=require("node:assert");const {chromium}=require("playwright");


const ROOT=process.cwd();


function serve(req,res){let u=decodeURIComponent((req.url||"/").split("?")[0]);if(!u.startsWith("/us/")){res.writeHead(404);return res.end();}let rel=u.slice(3)||"/index.html";if(rel==="/")rel="/index.html";const f=path.resolve(ROOT,"."+rel);fs.readFile(f,(e,d)=>{if(e){res.writeHead(404);return res.end();}res.writeHead(200,{"Content-Type":path.extname(f)===".js"?"text/javascript":path.extname(f)===".css"?"text/css":"text/html"});res.end(d);});}


(async()=>{const s=http.createServer(serve);await new Promise(r=>s.listen(0,"127.0.0.1",r));const base="http://127.0.0.1:"+s.address().port+"/us/";const b=await chromium.launch();const p=await b.newPage({viewport:{width:1440,height:1000}});const errors=[];p.on("console",m=>{if(m.type()==="error")errors.push(m.text())});p.on("requestfailed",r=>errors.push(r.url()));await p.goto(base,{waitUntil:"networkidle"});assert.ok((await p.locator("#momStrategySec h2").innerText()).includes("X2 Dual Engine"));for(const t of ["策略与模拟盘","宏观与情绪","新闻与讲话","系统运行状态"]){await p.getByRole("button",{name:t}).click();}assert.equal(await p.locator("text=EVOLVE").count(),0);
await p.goto(base+"strategy_lab.html",{waitUntil:"networkidle"});assert.equal(await p.locator("#rows tr").count(),10);await p.setViewportSize({width:390,height:844});const sw=await p.evaluate(()=>document.documentElement.scrollWidth),cw=await p.evaluate(()=>document.documentElement.clientWidth);console.log("MOBILE",{sw,cw,over:await p.evaluate(()=>Array.from(document.querySelectorAll("*")).map(e=>{const r=e.getBoundingClientRect();return {tag:e.tagName,id:e.id,cls:String(e.className),right:r.right,w:r.width}}).filter(x=>x.right>innerWidth+1).slice(0,10))});assert.ok(sw<=cw+2);assert.equal(errors.length,0,errors.join("\n"));await b.close();s.close();console.log("PASS");})().catch(e=>{console.error(e);process.exit(1)});


