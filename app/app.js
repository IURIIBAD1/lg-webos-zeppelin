(function(){
'use strict';
function $(id){return document.getElementById(id);}
function put(id,v){$(id).textContent=v;}
var d={},lang=-1,notice=0,received=0,lastSeen=0,dialog='',opener='main',busy=false,reading=false,serial=0,refs={},listKey='';
var metrics=['transport','bitrate','channel','packets','loss','jitter','last','gap','overruns','profile','display','source'];
var names={'youtube.leanback.v4':'YouTube','netflix':'Netflix','com.webos.app.livetv':'Live TV'};
metrics.forEach(function(key,i){
    var cell=document.createElement('div'), label=document.createElement('label'), val=document.createElement('strong');
    label.setAttribute('data-label',key);val.id='metric'+i;cell.appendChild(label);cell.appendChild(val);$('metrics').appendChild(cell);
});
for(var bar=0;bar<60;bar++)$('chart').appendChild(document.createElement('span'));
function t(key){return (words[key]||words.unknown)[lang];}
var inputNames={bluetooth:'Bluetooth',airplay:'AirPlay',spotify:'Spotify',upnp:'UPnP',spdif:'S/PDIF',
    audiogum:'Bowers & Wilkins Music',avs:'Alexa',qplay:'QPlay',Multiroom:'Multiroom'};
function reason(code){
    if(Object.prototype.hasOwnProperty.call(inputNames,code))return t('why_input')+' · '+inputNames[code];
    return t('why_'+(code||'uncertain'));
}
function renderEvents(){
    var box=$('events'),rows=(d.connectionEvents||[]).slice(-20).reverse();
    box.textContent='';
    if(!rows.length)put('events',t('noEvents'));
    rows.forEach(function(row){
        var div=document.createElement('div'),stamp=document.createElement('time'),date=new Date(row[0]*1000);
        stamp.textContent=pad(date.getDate())+'.'+pad(date.getMonth()+1)+'  '+pad(date.getHours())+':'+pad(date.getMinutes())+':'+pad(date.getSeconds());
        div.appendChild(stamp);div.appendChild(document.createTextNode(reason(row[1])));box.appendChild(div);
    });
}
var languages=['langTv','langRu','langEn'],preference='langTv';
var languageKey='zeppelin.language';
try{
    var saved=localStorage.getItem(languageKey);
    if(languages.indexOf(saved)!==-1)preference=saved;
}catch(ignore){}
languages.forEach(function(id){
    $(id).onclick=function(){
        preference=id;
        try{
            localStorage.setItem(languageKey,id);
            $('languageNotice').hidden=true;
        }catch(ignore){$('languageNotice').hidden=false;}
        render(d);
        $(id).focus();
    };
});
function translate(locale){
    if(preference!=='langTv')locale=preference==='langRu'?'ru':'en';
    languages.forEach(function(id){$(id).setAttribute('aria-pressed',String(id===preference));});

    var next=/^ru([-_]|$)/i.test(locale||window.webOSSystem&&window.webOSSystem.locale||navigator.language||'en')?0:1;
    if(next===lang)return;
    lang=next;
    document.documentElement.lang=lang?'en':'ru';
    Array.prototype.forEach.call(document.querySelectorAll('[data-label]'),function(el){el.textContent=t(el.getAttribute('data-label'));});
    $('legend').textContent='';
    t('legend').split('|').forEach(function(text,i){
        var label=document.createElement('span');label.className='s'+((i+1)%4);
        label.textContent=text;$('legend').appendChild(label);
    });
    $('mute').setAttribute('aria-label',t('mute'));
}
function fit(){
    var s=Math.min(innerWidth/1920,innerHeight/1080);
    $('stage').style.cssText='left:'+((innerWidth-1920*s)/2)+'px;top:'+((innerHeight-1080*s)/2)+'px;transform:scale('+s+')';
}
window.addEventListener('resize',fit);fit();
function online(){return d.phase==='streaming'||d.phase==='degraded';}
function disconnect(){return online()||d.running&&d.phase!=='unpaired'&&d.phase!=='released';}
function num(v){return typeof v==='number'&&isFinite(v);}
function fmt(n,p){return n.toFixed(p).replace('.',lang?'.':',');}
function ms(n){return num(n)?fmt(n,1)+t('ms'):'—';}
function pad(n){return n<10?'0'+n:String(n);}
function clock(){
    var n=Math.max(0,Math.floor((d.elapsed||0)+(Date.now()-received)/1000));
    put('timer',online()?pad(Math.floor(n/3600))+':'+pad(Math.floor(n/60)%60)+':'+pad(n%60):'—:—:—');
}
function source(){
    return d.source==='com.685631.3411'?t('kinopoisk'):d.source==='vkvideo'?t('vk'):names[d.source]||d.source||'—';
}
function hint(){
    var id=document.activeElement.id;
    put('hint',t(id==='main'&&online()?'stopHint':id==='main'&&disconnect()?'pendingHint':id==='auto'?'autoHint':'hint'));
}
function renderHistory(net){
    var on=online(), rr=on&&d.receiver&&num(d.reportAge)&&d.reportAge<=20?d.receiver:null;
    var fields=[on?'RTP / '+d.transport:null,on?t('rate'):null,net.channel,
        on&&num(d.packets)?String(d.packets).replace(/\B(?=(\d{3})+(?!\d))/g,' '):null,
        rr&&rr.lost,ms(rr&&rr.jitterMs),on&&num(d.reportAge)?Math.round(d.reportAge)+t('sec'):null,
        ms(on?d.maxGapMs:null),on?d.overruns:null,on?d.profile:null,on?d.displayOffset:null,source()];
    fields.forEach(function(v,i){put('metric'+i,v==null?'—':v);});
    var h=d.history||{}, severity=h.chart||[];
    Array.prototype.forEach.call($('chart').children,function(el,i){el.className='s'+(num(severity[i])?severity[i]:-1);});
    put('totals',[t('missed')+' '+(h.reports?h.loss:'—'),t('gaps')+' '+(h.intervals?h.late:'—'),
      t('xruns')+' '+(h.intervals?h.overruns:'—'),t('breaks')+' '+(h.breaks||0)].join('     ·     '));
    put('health',on&&!rr?t('fresh'):rr&&rr.lost>0&&net.frequency<2500?t('tip'):t('explain'));
}
var firstStatus=true, updateFailed=false, offered='', reviewing='', previousFocus='', installError=false;
function available(){return d.update&&d.update.state==='new'&&d.update.version;}
function installing(){return d.installState==='download'||d.installState==='install';}
function dismiss(){
    reviewing='';$('offer').hidden=true;
    var el=$(previousFocus);
    (el&&el.offsetWidth?el:$(dialog?'close':'main')).focus();
}
function review(){
    if(!available()||installing()||busy)return;
    previousFocus=document.activeElement.id;
    offered=reviewing=available();
    $('offer').hidden=false;
    put('offerTitle',t('new')+' '+reviewing);
    put('offerText',t('confirmUpdate'));
    $('later').focus();
}
$('later').onclick=dismiss;
$('accept').onclick=function(){
    if(!reviewing||reviewing!==available()||installing()||busy)return;
    var version=reviewing;
    dismiss();installError=false;
    if(!dialog)sheet('settings','options');
    call('install',version);
};
function renderSettings(){
    var choices=d.choices||[], key=JSON.stringify(choices), scan=d.scanState;
    if(key!==listKey){
        if($('choices').contains(document.activeElement))$('scan').focus();
        listKey=key;$('choices').textContent='';
        choices.forEach(function(item,i){
            var b=document.createElement('button');b.id='pair'+i;
            b.textContent=item.name+'  ·  '+item.ip;
            b.onclick=function(){if(d.canScan)call(b.id);};
            $('choices').appendChild(b);
        });
    }
    $('choices').hidden=!d.canScan;
    if(!d.canScan&&scan!=='running'&&document.activeElement.id==='scan')$('close').focus();
    $('scan').setAttribute('aria-disabled',String(!d.canScan));
    put('scanHelp',t(scan==='running'?'scanning':!d.canScan?'scanLock':choices.length?'choose':
        scan==='error'?'error':scan==='empty'?'empty':'findHint'));
    var u=updateFailed?{state:'error'}:d.update||{state:'idle'};
    var result=t(u.state==='error'?'failure':u.state);
    if(u.state==='current'||u.state==='new')result+=' '+u.version;
    var failure=installError||d.installState==='failed';
    if(installing())result=t(d.installState);
    else if(failure&&available())result=t('installError');
    put('updates',t(available()?'offerUpdate':'updates'));
    $('updates').setAttribute('aria-disabled',String(installing()));
    $('latest').setAttribute('data-state',installing()?'checking':failure&&available()?'error':u.state);
    if($('latest').textContent!==result)put('latest',result);
    put('version',t('ver')+'  '+(d.appVersion||'—'));
}
function render(x){
    if(d.since!==x.since||d.elapsed!==x.elapsed||!received)received=Date.now();
    d=x;translate(d.locale);
    $('options').classList.toggle('available',!!available());
    if(reviewing&&(reviewing!==available()||installing()))dismiss();
    if(firstStatus&&d.returnValue&&!document.hidden){
        firstStatus=false;
        if(available()&&!dialog&&!reviewing&&offered!==available())review();
    }
    var on=online(), net=d.network||{}, phase=words[d.phase]?d.phase:'unknown';
    document.body.classList.toggle('online',on);
    document.body.classList.toggle('muted',!!d.muted&&on);
    var occupied=phase==='speaker_busy',why=d.busyReason;
    var title=occupied&&['previous','closing'].indexOf(why)>=0?'recovering':
        occupied&&(!why||why==='starting'||why==='uncertain')?'waitingSpeaker':phase;
    put('state',t(title));clock();
    put('device',d.speakerName||'');
    put('setup',on&&d.connectMs>0?t('start')+fmt(d.connectMs/1000,2)+t('sec'):'');
    put('message',Date.now()<notice||x.notice?t('error'):occupied?reason(why):words[phase+'Help']?t(phase+'Help'):t(x.muted?'disabled':x.signal?'sending':'silent'));
    put('main',t(on?'connected':phase==='unpaired'?'pair':['connecting','stopping'].indexOf(phase)>=0?phase:disconnect()?'stop':'connect'));
    $('main').setAttribute('aria-label',on?t('stop'):$('main').textContent);
    put('level',on&&num(x.volume)?x.volume:'—');$('fill').style.width=(on&&num(x.volume)?Math.max(0,Math.min(x.volume*2,100)):0)+'%';
    put('source',source());put('format',on&&d.format==='L24/48000/2'?'PCM  ·  '+t('pcm'):'—');
    put('ssid',net.type==='wired'?'Ethernet':net.ssid||'—');
    var freq=net.frequency,band=freq>=5925?'6':freq>=4900?'5':freq>=2400&&freq<2500?fmt(2.4,1):'';
    put('radio',net.type==='wired'?t('wired'):[band?band+t('ghz'):'',num(net.signalLevel)?net.signalLevel+t('dbm'):''].filter(Boolean).join('  ·  ')||'—');
    $('auto').setAttribute('aria-disabled',String(!d.autoCapable));
    $('auto').setAttribute('aria-checked',String(!!d.auto));
    if(dialog){
        put('dialogTitle',t(dialog==='settings'?'options':dialog));
        put('eventsButton',t(dialog==='events'?'network':'events'));
        if(dialog==='network')renderHistory(net);else if(dialog==='events')renderEvents();else renderSettings();
    }
    hint();
}
function call(method,version){
    var read=method==='status';
    if(busy||(read&&reading))return;
    if(read)reading=true;else busy=true;
    var id=++serial,done=false,b,timer=setTimeout(function(){end(null);},read?4300:11000);
    function end(data){
        if(done)return;done=true;clearTimeout(timer);
        if(read)reading=false;else busy=false;
        if(b){b.onservicecallback=function(){};try{b.cancel();}catch(e){}}
        delete refs[id];
        if(id!==serial)return;
        if(data&&data.returnValue&&data.phase){
            if(method==='updates')updateFailed=false;
            if(/^pair/.test(method))close();
            lastSeen=Date.now();render(data);
        }else if(method==='install'){
            installError=true;
            if(dialog==='settings')renderSettings();
        }else if(method==='updates'){
            updateFailed=true;
            if(dialog==='settings')renderSettings();
        }else if(!read){
            notice=Date.now()+4200;put(dialog==='settings'?'scanHelp':'message',t('error'));
        }else if(Date.now()-lastSeen>6000)render({phase:'unknown',locale:d.locale});
    }
    try{
        b=refs[id]=new PalmServiceBridge();
        b.onservicecallback=function(raw){var x;try{x=JSON.parse(raw);}catch(e){}end(x);};
        b.call('luna://local.zeppelin.bridge.service/'+method,version?JSON.stringify({version:version}):'{}');
    }catch(e){end(null);}
}
function sheet(which,origin){
    dialog=which;opener=origin;$('dialog').hidden=false;
    $('events').hidden=which!=='events';$('eventsButton').hidden=which==='settings';
    $('settings').hidden=which!=='settings';$('network').hidden=which!=='network';
    render(d);$(which==='settings'?(origin==='main'&&d.canScan?'scan':preference):'close').focus();
}
$('eventsButton').onclick=function(){sheet(dialog==='events'?'network':'events','more');$('eventsButton').focus();};
function close(){dialog='';$('dialog').hidden=true;$(opener).focus();}
$('options').onclick=function(){sheet('settings','options');};
$('main').onclick=function(){
    if(d.phase==='unpaired'){sheet('settings','main');if(d.canScan)call('scan');return;}
    if(d.phase!=='connecting'&&d.phase!=='stopping')call(disconnect()?'stop':'start');
};
$('more').onclick=function(){sheet('network','more');};$('close').onclick=close;
$('scan').onclick=function(){if(d.canScan)call('scan');};
$('updates').onclick=function(){if(installing())return;if(available())review();else call('updates');};
['minus','plus','mute'].forEach(function(k,i){
    $(k).onclick=function(){if(online())call(['down','up','mute'][i]);else put('message',t('first'));};
});
$('auto').onclick=function(){if(d.autoCapable&&typeof d.auto==='boolean')call(d.auto?'autoOff':'autoOn');};
var nav={main:['main','options','more','minus'],more:['main','options','more','mute'],options:['main','options','options','more'],minus:['minus','main','plus','auto'],plus:['minus','main','mute','auto'],mute:['plus','more','mute','auto'],auto:['auto','mute','auto','auto']};
document.addEventListener('focusin',hint);
document.addEventListener('keydown',function(e){
    var k=e.keyCode,f=document.activeElement.id;
    if(reviewing){
        e.preventDefault();
        if(k===461||k===27||k===8)dismiss();
        else if(k===13&&!e.repeat&&(f==='accept'||f==='later'))$(f).click();
        else if(k===37)$('later').focus();
        else if(k===39)$('accept').focus();
        else if(k===9)$(f==='later'?'accept':'later').focus();
        return;
    }
    if(k===461||k===27||k===8){
        if(dialog==='events'){e.preventDefault();$('eventsButton').click();return;}
        if(dialog){e.preventDefault();close();}
        else if(window.webOS&&webOS.platformBack){e.preventDefault();webOS.platformBack();}
        return;
    }
    var order=['close'];
    if(dialog==='network'||dialog==='events')order.push('eventsButton');
    if(dialog==='settings'){
        order=order.concat(languages);
        if(d.canScan||d.scanState==='running'){order.push('scan');if(d.canScan)(d.choices||[]).forEach(function(_,i){order.push('pair'+i);});}
        order.push('updates');
    }
    if(k===13){
        e.preventDefault();
        if(!e.repeat)$(dialog?(order.indexOf(f)>=0?f:'close'):(nav[f]?f:'main')).click();
        return;
    }
    if(k>=37&&k<=40||k===9){
        e.preventDefault();
        if(dialog){
            var langIndex=languages.indexOf(f);
            if(langIndex!==-1&&k!==9){
                if(k===38)$('close').focus();
                else if(k===40)$(order[4]).focus();
                else $(languages[(langIndex+(k===37?2:1))%3]).focus();
                return;
            }
            if(k===40&&f==='close'||k===38&&f===order[4]){$(preference).focus();return;}
            var i=order.indexOf(f),step=k===37||k===38||k===9&&e.shiftKey?-1:1;
            if(/^pair/.test(f)&&(k===38||k===40))step*=2;
            if(f==='pair0'&&k===38)step=-1;
            if(f==='updates'&&k===40)step=1;
            if(i+step>=order.length&&/^pair/.test(f))step=1;
            $(order[(i+step+order.length)%order.length]).focus();
        }else $((nav[f]||nav.main)[k===9?2:k-37]).focus();
    }
});
render({phase:'unknown'});$('main').focus();call('status');
setInterval(function(){if(!document.hidden)call('status');},1500);
setInterval(clock,500);
document.addEventListener('visibilitychange',function(){if(document.hidden)firstStatus=true;else call('status');});
})();
