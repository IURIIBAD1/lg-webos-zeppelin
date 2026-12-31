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
   window.fixture={returnValue:true,appVersion:'2.3.7',indicatorState:'active',locale:'ru-RU',phase:'streaming',paired:true,auto:true,autoCapable:true,speakerName:'Гостиная',volume:18,muted:false,network:{type:'wifi',frequency:5220,channel:44,ssid:'Studio Wi-Fi',signalLevel:-56},source:'youtube.leanback.v4',format:'L24/48000/2',elapsed:2841.2,since:1346,connectMs:1280,signal:true,profile:'-100',displayOffset:600,transport:'UDP',maxGapMs:13.99,reportAge:1.9,packets:710301,overruns:0,receiver:{lost:0,jitterMs:1.979},history:{intervals:12,reports:true,chart:Array.from({length:60},(_,i)=>i<20?-1:i===24?3:i===40?2:1),late:1,loss:3,overruns:0,breaks:1}};
   if(sessionStorage.getItem('newRelease'))window.fixture.update={state:'new',version:'2.4.1'};
   window.PalmServiceBridge=function(){
    this.cancel=function(){};
    this.call=function(uri,raw){
     let method=uri.split('/').pop();window.calls.push(method);
     let s=window.fixture;
     if(method==='install'){window.requested=JSON.parse(raw).version;s.installState='download'}
     if(method==='scan'){s.scanState='found';s.choices=[{name:'Living Room',ip:'10.0.0.4'},{name:'Bedroom',ip:'10.0.0.5'}]}
     if(method==='updates'&&window.bridgeError){this.onservicecallback('{"returnValue":false}');return}
     if(method==='updates')s.update={state:'new',version:'2.4.0'};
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
 const entries=Array.from({length:20},(_,i)=>[1700000000+i,['previous','bluetooth','closing','recovered','occupied','uncertain'][i%6]]);
 await refresh({connectionEvents:entries,phase:'speaker_busy',busyReason:'bluetooth',running:true});
 await press('ArrowLeft Enter');
 assert.equal(await read('dialogTitle'),'Журнал подключений');
 assert.equal(await page.locator('#events div').count(),20);
 assert.match(await read('events'),/Bluetooth/);
 assert.ok(await page.locator('#events').evaluate(el=>el.getBoundingClientRect().bottom<=innerHeight));
 await snap('events-ru');
 await press('Escape Escape');
 assert.match(await read('message'),/Bluetooth/);
 await refresh({busyReason:'starting'});
 assert.equal(await read('state'),'Ожидание колонки');
 await refresh({busyReason:'previous',locale:'en-GB'});
 assert.equal(await read('state'),'Restoring connection');
 await snap('previous-en');
 await press('Enter ArrowLeft Enter');
 assert.equal(await read('dialogTitle'),'Connection history');
 await snap('events-en');
 await press('Escape');
 await refresh({phase:'streaming',running:false,locale:'ru-RU'});
 await press('Escape ArrowLeft ArrowDown ArrowRight Enter ArrowRight Enter ArrowDown Enter');
 assert.equal(await read('level'),'19');assert.equal(await page.locator('#auto').getAttribute('aria-checked'),'false');
 assert.equal(await page.evaluate(()=>fixture.muted),true);
 await refresh({locale:'en-GB',phase:'unpaired',canScan:true,paired:false,speakerName:'',network:{},source:''});await press('ArrowUp ArrowUp ArrowLeft Enter');
 await snap('pair-en');
 assert.equal(await read('pair0'),'Living Room  ·  10.0.0.4');
 await press('ArrowDown Enter');assert.equal(await read('main'),'Connecting…');
 await refresh({phase:'streaming',network:{type:'wired'},source:'vkvideo',canScan:false,reportAge:2});
 await snap('home-en');await press('ArrowUp Enter ArrowDown');
 assert.equal(await page.locator('#indicator').count(),0);
 assert.equal(await page.evaluate(()=>document.activeElement.id),'updates');
 await press('Enter');
 assert.match(await read('latest'),/2.4.0/);assert.equal(await read('source'),'VK Video');
 await press('Escape');assert.equal(await page.evaluate(()=>document.activeElement.id),'options');
 await refresh({phase:'searching',running:true,canScan:false});
 assert.equal(await read('main'),'Disconnect');
 await press('ArrowLeft Enter');assert.equal(await page.evaluate(()=>calls.at(-1)),'stop');
 await refresh({phase:'released',running:true});
 assert.equal(await read('main'),'Connect');
 await press('Enter');assert.equal(await page.evaluate(()=>calls.at(-1)),'start');
 await page.reload();
 await press('ArrowUp Enter');
 const selected=()=>page.locator('#languages [aria-pressed=true]').getAttribute('id');
 assert.equal(await selected(),'langTv');
 async function checkUpdate(state,version,label,color){
  await refresh({update:{state,version}});
  const latest=page.locator('#latest');
  assert.equal(await latest.innerText(),label);
  assert.equal(await latest.getAttribute('data-state'),state);
  const style=await latest.evaluate(e=>[getComputedStyle(e).color,getComputedStyle(e,'::before').backgroundColor,e.scrollWidth<=e.clientWidth+1]);
  if(color)assert.deepEqual(style,[color,color,true]);
 }
 const green='rgb(121, 239, 210)',orange='rgb(255, 203, 136)',red='rgb(255, 147, 142)';
 await checkUpdate('new','2.4.0','Доступно обновление 2.4.0',orange);
 await checkUpdate('error',undefined,'Не удалось проверить обновления',red);
 await checkUpdate('ahead','2.1.0','Версия на ТВ новее релиза на GitHub');
 await checkUpdate('current','2.3.7','Установлена последняя версия 2.3.7',green);
 assert.match(await read('version'),/2\.3\.7/);
 await snap('language-ru');
 await press('ArrowRight ArrowRight Enter');
 assert.equal(await selected(),'langEn');
 assert.equal(await read('languageLabel'),'App language');
 await refresh({locale:'ru-RU'});
 assert.equal(await read('main'),'Connected');
 await checkUpdate('error',undefined,'Could not check for updates',red);
 await checkUpdate('new','2.4.0','Update available 2.4.0',orange);
 await checkUpdate('current','2.3.7','You have the latest version 2.3.7',green);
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
 assert.ok(await page.locator('#dialog .sheet').evaluate(el=>el.getBoundingClientRect().height <= innerHeight));
 assert.deepEqual(await page.evaluate(()=>calls.filter(x=>x!=='status')),[]);
 await page.evaluate(()=>{window.bridgeError=true});
 await page.locator('#updates').click();
 assert.equal(await read('latest'),'Не удалось проверить обновления');
 await page.evaluate(()=>{window.bridgeError=false});
 await page.locator('#updates').click();
 assert.equal(await read('latest'),'Доступно обновление 2.4.0');
 await page.locator('#updates').click();
 assert.equal(await page.evaluate(()=>document.activeElement.id),'later');
 await press('Enter');
 assert.equal(await page.evaluate(()=>calls.includes('install')),false);
 await press('Escape');
 await page.evaluate(()=>sessionStorage.setItem('newRelease','yes'));await page.reload();
 assert.equal(await page.evaluate(()=>document.activeElement.id),'later');
 await snap('offer-ru');
 await press('ArrowRight Enter');
 assert.equal(await page.evaluate(()=>window.requested),'2.4.1');
 assert.match(await read('latest'),/подпись/);
 assert.equal(await page.locator('#updates').isDisabled(),true);
 await press('Enter');
 assert.equal(await page.evaluate(()=>calls.filter(m=>m==='install').length),1);
 await page.goto(pathToFileURL(path.resolve('app/meter.html')).href);
 for (const [value,stamp,expected] of [[16,101,16],[15,102,15],[14,103,14],[18,102,14],[50,104,50],[0,105,0]]){
   await page.evaluate(detail=>document.dispatchEvent(new CustomEvent('webOSRelaunch',{detail})),{value,stamp});
   assert.equal(await read('number'),String(expected));
   assert.equal(await page.locator('#fill').evaluate(el=>el.style.height),expected*2+'%');
 }
 // On the tested LG, the optical-output symbol begins at x=889 on a 960-wide plane.
 for(const width of [960,1280,1920,3840]){
  await page.setViewportSize({width,height:width*9/16});
  await page.evaluate(stamp=>document.dispatchEvent(new CustomEvent('webOSRelaunch',{detail:{value:50,stamp}})),width);
  const bounds=await page.locator('#meter').boundingBox();
  assert.ok(Math.abs((bounds.x+bounds.width/2)*960/width-906)<1);
  assert.ok(bounds.x+bounds.width<width*.98);
  assert.ok(bounds.width>=width*.067);
  assert.ok(bounds.x>width*.8&&bounds.y>=0&&bounds.y+bounds.height<=width*9/16);
  assert.ok(await page.locator('#number').evaluate(el=>el.offsetWidth<=el.parentElement.clientWidth));
  assert.ok((await page.locator('#bar').boundingBox()).width>=width*.0079);
 }
 console.log('OK: app, update confirmation, meter');assert.deepEqual(errors,[]);
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
