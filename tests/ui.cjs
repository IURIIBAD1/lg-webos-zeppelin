const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try {
 const page=await browser.newPage({viewport:{width:1280,height:720}});
 let errors=[];page.on('pageerror',e=>errors.push(String(e)));
 await page.addInitScript(()=>{
   window.calls=[];
   window.fixture={returnValue:true,appVersion:'2.1.0',locale:'ru-RU',phase:'streaming',paired:true,auto:true,autoCapable:true,speakerName:'Гостиная',volume:18,muted:false,network:{type:'wifi',frequency:5220,channel:44,ssid:'Studio Wi-Fi',signalLevel:-56},source:'youtube.leanback.v4',format:'L24/48000/2',elapsed:2841.2,since:1346,connectMs:1280,signal:true,profile:'-100',displayOffset:600,transport:'UDP',maxGapMs:13.99,reportAge:1.9,packets:710301,overruns:0,receiver:{lost:0,jitterMs:1.979},history:{intervals:12,reports:true,chart:Array.from({length:60},(_,i)=>i<20?-1:i===24?3:i===40?2:1),late:1,loss:3,overruns:0,breaks:1}};
   window.PalmServiceBridge=function(){
    this.cancel=function(){};
    this.call=function(uri){
     let method=uri.split('/').pop();window.calls.push(method);
     let s=window.fixture;
     if(method==='scan'){s.scanState='found';s.choices=[{name:'Living Room',ip:'10.0.0.4'},{name:'Bedroom',ip:'10.0.0.5'}]}
     if(method==='updates')s.update={state:'new',version:'2.2.0'};
     if(method==='pair0'){s.paired=true;s.phase='connecting'}
     if(method==='autoOff')s.auto=false;
     if(method==='up')s.volume++;
     if(method==='mute')s.muted=!s.muted;
     this.onservicecallback(JSON.stringify(s));
    };
   };
 });
 await page.goto(pathToFileURL(path.resolve('app/index.html')).href);
 const press=async keys=>{for(let k of keys.split(' '))await page.keyboard.press(k)};
 const read=id=>page.locator('#'+id).textContent();
 const refresh=data=>page.evaluate(x=>{Object.assign(window.fixture,x);document.dispatchEvent(new Event('visibilitychange'))},data);
 async function snap(name){
  await page.waitForTimeout(330);
  const clips=await page.evaluate(()=>Array.from(document.querySelectorAll('button,strong,label,#message,#radio,.sheet,#stage')).filter(el=>el.offsetWidth&&(el.scrollWidth>el.clientWidth+2||el.scrollHeight>el.clientHeight+2)).map(el=>[el.id||el.tagName,el.scrollWidth-el.clientWidth,el.scrollHeight-el.clientHeight]));
  assert.deepEqual(clips,[],name+' layout overflow');
  if(process.env.ZP_PREVIEW)await page.screenshot({path:path.join(process.env.ZP_PREVIEW,name+'.png')});
 }
 assert.equal(await read('source'),'YouTube');assert.equal(await read('main'),'Подключено');
 assert.match(await read('hint'),/выберите «Подключено»/);
 assert.doesNotMatch(await read('hint'),/\bOK\b|ОК /);
 await snap('home-ru');await press('ArrowRight Enter');await snap('network-ru');
 assert.equal(await read('metric4'),'0');
 await refresh({reportAge:60});assert.equal(await read('metric4'),'—');
 await press('Escape ArrowLeft ArrowDown ArrowRight Enter ArrowRight Enter ArrowDown Enter');
 assert.equal(await read('level'),'19');assert.equal(await page.locator('#auto').getAttribute('aria-checked'),'false');
 assert.equal(await page.evaluate(()=>fixture.muted),true);
 await refresh({locale:'en-GB',phase:'unpaired',canScan:true,paired:false,speakerName:'',network:{},source:''});await press('ArrowUp ArrowUp ArrowLeft Enter');
 await snap('pair-en');
 assert.equal(await read('pair0'),'Living Room  ·  10.0.0.4');
 await press('ArrowDown Enter');assert.equal(await read('main'),'Connecting…');
 await refresh({phase:'streaming',network:{type:'wired'},source:'vkvideo',canScan:false,reportAge:2});
 await snap('home-en');await press('ArrowUp Enter ArrowDown Enter');
 assert.match(await read('latest'),/2.2.0/);assert.equal(await read('source'),'VK Video');
 await press('Escape');assert.equal(await page.evaluate(()=>document.activeElement.id),'options');
 await refresh({phase:'searching',running:true,canScan:false});
 assert.equal(await read('main'),'Disconnect');
 await press('ArrowLeft Enter');assert.equal(await page.evaluate(()=>calls.at(-1)),'stop');
 await page.reload();
 await press('ArrowUp Enter');
 const selected=()=>page.locator('#languages [aria-pressed=true]').getAttribute('id');
 assert.equal(await selected(),'langTv');
 await snap('language-ru');
 await press('ArrowRight ArrowRight Enter');
 assert.equal(await selected(),'langEn');
 assert.equal(await read('languageLabel'),'App language');
 await refresh({locale:'ru-RU'});
 assert.equal(await read('main'),'Connected');
 await snap('language-en');
 await page.reload();
 assert.equal(await read('main'),'Connected');
 await press('ArrowUp Enter ArrowLeft Enter');
 assert.equal(await selected(),'langRu');
 await refresh({locale:'en-GB'});
 assert.equal(await read('main'),'Подключено');
 await press('ArrowLeft Enter');
 assert.equal(await selected(),'langTv');
 assert.equal(await read('main'),'Connected');
 await refresh({locale:'ru-RU',canScan:true,choices:Array.from({length:6},(_,i)=>({name:'Device '+i,ip:'10.0.0.'+(10+i)}))});
 assert.equal(await read('main'),'Подключено');
 assert.ok(await page.locator('.sheet').evaluate(el=>el.getBoundingClientRect().height <= innerHeight));
 assert.deepEqual(await page.evaluate(()=>calls.filter(x=>x!=='status')),[]);
 console.log('OK',await page.evaluate(()=>calls.join(',')));assert.deepEqual(errors,[]);
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
