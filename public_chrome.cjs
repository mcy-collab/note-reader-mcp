'use strict';
const {chromium}=require('playwright-core');
const kindRe=/^\/(note|video|user)\/([A-Za-z0-9_-]+)\/?$/;
const mainHosts=new Set(['www.douyin.com','douyin.com','m.douyin.com']);
const resourceDomains=['douyin.com','douyinstatic.com','douyinvod.com','douyinpic.com','douyincdn.com','bytedance.com','byteimg.com','bytecdn.cn','bytegoofy.com','pstatp.com','snssdk.com','amemv.com','volccdn.com','zijieapi.com','ibytedtos.com','toutiaoimg.com','bdxiguaimg.com'];
function same(value, part, id){
  try{const u=new URL(value);const m=u.pathname.match(kindRe);
  return u.protocol==='https:' && !u.username && !u.password && !u.port && mainHosts.has(u.hostname) && m?.[1]===part && m?.[2]===id;
  }catch{return false;}
}
function digest(part){
  const n=(t,l=400)=>typeof t==='string'?t.replace(/\s+/g,' ').trim().slice(0,l):'';
  const visible=(e)=>{const a=e?.getBoundingClientRect();return a?.width>0&&a.height>0&&a.bottom>0&&a.right>0&&a.top<innerHeight&&a.left<innerWidth&&getComputedStyle(e).visibility!=='hidden'&&!e.closest('[hidden],[aria-hidden=true]');}
  const picked=(s)=>Array.from(document.querySelectorAll(s)).find(visible);
  let title=n(document.title,300).replace(/\s*[-｜|]\s*抖音.*$/,'');
  const dialog=Array.from(document.querySelectorAll('dialog[open],[aria-modal=true],[role=dialog]')).filter(visible)
    .map(x=>n(x.innerText,600)).join(' ');
  const head=n(picked('h1')?.innerText,200);
  const challenge=/安全验证|访问验证|拖动滑块|完成验证后|访问受限|请先登录|登录后继续|登录后免费畅享/;
  if(challenge.test(title)||challenge.test(head)||challenge.test(dialog))return {status:'ACCESS_REQUIRED'};
  if(!title||/^(抖音|抖音短视频|抖音网页版|记录美好生活|登录抖音)/.test(title))return {status:'NO_CONTENT'};
  let obs={title};
  if(part!=='user'){
    const main=picked('main[data-e2e="note-detail"],main[data-e2e="video-detail"]');
    const node=picked('[data-e2e="video-desc"],[data-e2e="video-detail-desc"],[data-e2e="note-desc"],article h1');
    const tw=Array.from(document.querySelectorAll('a[href*="/hashtag/"]')).slice(0,100).find(visible);
    let near=tw?.parentElement;
    let candidate=n(node?.innerText,1800);
    for(let i=0;!candidate&&near&&near!==main&&i<5;i++,near=near.parentElement){
      const a=n(near.innerText,1800); if(visible(near)&&a.startsWith(title.slice(0,10))&&a.length<1200&&!/发布时间|相关推荐/.test(a))candidate=a;
    }
    obs.caption=candidate.startsWith(title.slice(0,10))?candidate:title;
    obs.caption_source=obs.caption===title?'document_title':'visible_post_caption';
    let a=Array.from(document.querySelectorAll('a[href*="/user/"]')).slice(0,100).find(x=>visible(x)&&!x.pathname.endsWith('/self')&& n(x.innerText,200) && !['我','我的'].includes(n(x.innerText,20)));
    obs.author=n(a?.innerText,120);
    const date=Array.from(document.querySelectorAll('time,span,div')).slice(0,2000).find(x=>visible(x)&&/^发布时间[：:]\s*\d{4}-\d{2}-\d{2}/.test(n(x.innerText,90))&&n(x.innerText,90).length<42);
    obs.published_at=n(date?.innerText,80).replace(/^发布时间[：:]\s*/,'');
    const player=main?.querySelector('[data-e2e="player-container"]');
    if(player){
      obs.metrics={};
      for(const [name,sel] of [['likes','[data-e2e="video-player-digg"]'],['comments','[data-e2e="feed-comment-icon"]']]){
        const v=player.querySelector(sel), val=n(v?.innerText,20);
        if(visible(v)&&/^\d+(?:\.\d+)?[万亿]?$/.test(val))obs.metrics[name]=val;
      }
    }
    if(part==='note'&&player)obs.visible_picture_count=new Set(Array.from(player.querySelectorAll('img')).filter(x=>visible(x)&&(x.currentSrc||x.src).includes('aweme-images')&&x.naturalWidth>0).map(x=>new URL(x.currentSrc||x.src).pathname)).size;
  }
  return {status:'OK',...obs};
}
async function run(){
  const url=process.argv[2];if(!url)throw new Error('need URL');const u=new URL(url),m=u.pathname.match(kindRe);
  if(!m||u.search||u.hash||!same(url,m[1],m[2]))throw new Error('bad URL');
  const [part,id]=m.slice(1);
  const browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true,timeout:9000});
  try {
    const context=await browser.newContext({acceptDownloads:false,serviceWorkers:'block',permissions:[],viewport:{width:1360,height:950}});
    const page=await context.newPage();
    await context.route('**/*',route=>{
      const rq=route.request();const u=new URL(rq.url());
      if(u.protocol!=='https:'||u.port||u.username||u.password||rq.method()!=='GET')return route.abort();
      if(rq.isNavigationRequest()&&!same(rq.url(),part,id))return route.abort();
      if(!resourceDomains.some(d=>u.hostname===d||u.hostname.endsWith('.'+d)))return route.abort();
      if(rq.resourceType()==='media')return route.abort();
      return route.continue();
    });
    let res;
    try{res=await page.goto(url,{waitUntil:'domcontentloaded',timeout:12000});}
    catch(e){if(!same(page.url(),part,id))return {status:'UPSTREAM_FAILED'};}
    if(res?.status()===429)return {status:'RATE_LIMITED'};
    if([401,403].includes(res?.status())||!same(page.url(),part,id))return {status:'ACCESS_REQUIRED'};
    for(let i=0;i<16;i++){
      const got=await page.evaluate(digest,part);
      if(got.status==='ACCESS_REQUIRED')return got;
      if(got.status==='OK'&&(part==='user'||got.author&&got.caption_source==='visible_post_caption'&&(part!=='note'||got.visible_picture_count>0)||i>=13))return got;
      await new Promise(r=>setTimeout(r,450));
    }
    return {status:'NO_CONTENT'};
  }finally{await browser.close();}
}
run().then(got=>process.stdout.write(JSON.stringify(got))).catch(()=>process.stdout.write(JSON.stringify({status:'RENDERER_UNAVAILABLE'})));
