(function(){
'use strict';
var $=function(id){return document.getElementById(id);};
function put(k,v){$(k).textContent=v;}
function fit(){
    var s=Math.min(innerWidth/1920,innerHeight/1080);
    $('stage').style.cssText='left:'+((innerWidth-1920*s)/2)+'px;top:'+((innerHeight-1080*s)/2)+'px;transform:scale('+s+')';
}
window.addEventListener('resize',fit);fit();
var d={},busy=false,reading=false,serial=0,received=0,lastSeen=0,notice='',expires=0,refs={};
var states={streaming:['Подключено',''],connecting:['Подключение','Ждём подтверждения от колонки…'],degraded:['Связь нестабильна','Передача идёт. Колонка отвечает с задержкой.'],stopped:['Отключено','Выберите «Подключить» для передачи звука.'],stopping:['Отключение','Восстанавливаем прежний выход звука LG…'],retry:['Повторное подключение','Проверьте питание колонки и сеть.'],speaker_busy:['Колонка занята','Завершите воспроизведение с другого устройства.'],released:['Связь завершена','Источник звука изменился. Можно подключиться заново.'],other_output:['Другой выход LG','Выберите динамики ТВ в настройках звука.'],standby:['Режим ожидания','Ожидаем включения телевизора.'],unknown:['Нет связи со службой','Проверьте запуск службы Zeppelin на LG.']};
function online(){return d.phase==='streaming'||d.phase==='degraded';}
function num(v){return typeof v==='number'&&isFinite(v);}
function ms(v){return num(v)?v.toFixed(1).replace('.',',')+' мс':'—';}
function pad(n){return n<10?'0'+n:String(n);}
function clock(){
    var n=Math.max(0,Math.floor((d.elapsed||0)+(Date.now()-received)/1000));
    put('timer',online()?pad(Math.floor(n/3600))+':'+pad(Math.floor(n/60)%60)+':'+pad(n%60):'—:—:—');
}
function hint(){
    var id=document.activeElement.id;
    if(id==='auto'){put('hint',d.auto?'OK выключит автоподключение при старте ТВ':'OK включит автоподключение при старте ТВ');return;}
    put('hint',id==='main'&&online()?(d.auto?'OK отключит колонку до перезапуска ТВ':'OK отключит колонку'):id==='mute'?'OK включает и выключает звук':id==='more'?'OK откроет статистику передачи':'Стрелки для выбора · OK для действия');
}
function render(x){
    if(d.since!==x.since||d.elapsed!==x.elapsed||!received)received=Date.now();
    d=x;
    var on=online(), st=states[x.phase]||states.unknown, l24=on&&x.format==='L24/48000/2';
    var rr=on&&x.receiver&&num(x.reportAge)&&x.reportAge<=20?x.receiver:null;
    document.body.classList.toggle('online',on);
    document.body.classList.toggle('muted',!!x.muted&&on);
    put('state',st[0]);clock();
    put('setup',on&&x.connectMs>0?'Старт за '+(x.connectMs/1000).toFixed(2).replace('.',',')+' с':'');
    put('message',(Date.now()<expires&&notice)||x.notice||st[1]||(x.muted?'Звук колонки выключен':x.signal?'Телевизор передаёт звук на Zeppelin':'Входной сигнал без звука'));
    put('caption',on?'Подключено':x.phase==='connecting'?'Подключение…':x.phase==='stopping'?'Отключение…':'Подключить');
    $('main').setAttribute('aria-label',on?'Подключено. Отключить колонку':'Подключить колонку');
    put('level',on&&num(x.volume)?x.volume:'—');$('fill').style.width=(on&&num(x.volume)?Math.max(0,Math.min(x.volume*2,100)):0)+'%';
    put('format',l24?'PCM · RTP L24':'—');put('quality',l24?'24 бит / 48 кГц':'—');put('channels',l24?'Стерео':'—');
    put('comp',on&&x.profile?'Профиль '+String(x.profile).replace('-','−'):'—');
    var known=typeof x.auto==='boolean'&&x.autoCapable===true;
    $('auto').setAttribute('aria-disabled',String(!known));
    if(known)$('auto').setAttribute('aria-checked',String(x.auto));
    put('autoText',known?(x.auto?'Вкл.':'Выкл.'):'—');
    put('connection',on?(x.transport==='TCP'?'RTP / TCP':'RTP / UDP'):'—');put('bitrate',l24?'2,304 Мбит/с':'—');
    put('packets',on&&num(x.packets)?String(x.packets).replace(/\B(?=(\d{3})+(?!\d))/g,' '):'—');
    put('loss',rr&&num(rr.lost)?String(rr.lost):'Нет отчёта');
    put('jitter',ms(rr&&rr.jitterMs));put('gap',ms(on?x.maxGapMs:null));
    put('overruns',on&&num(x.overruns)?x.overruns:'—');put('display',on&&num(x.displayOffset)?String(x.displayOffset)+' мс':'—');
    put('health',!on?'Нет активной передачи':!rr?'Ждём свежий отчёт от колонки':x.phase==='degraded'?'Колонка медленно отвечает на команды':rr.lost>0?'Колонка сообщила о потере пакетов':'Последний отчёт колонки получен '+Math.round(x.reportAge)+' с назад');
    hint();
}
function call(method){
    var read=method==='status';
    if(busy||(read&&reading))return;
    if(read)reading=true;else busy=true;
    var id=++serial,done=false,b,t=setTimeout(function(){end(null);},read?4300:11000);
    function end(data){
        if(done)return;done=true;clearTimeout(t);
        if(read)reading=false;else busy=false;
        if(b){b.onservicecallback=function(){};try{b.cancel();}catch(e){}}
        delete refs[id];
        if(id!==serial)return;
        if(data&&data.returnValue&&data.phase){lastSeen=Date.now();render(data);}
        else if(!read){notice=data&&data.errorText||'Не удалось выполнить команду';expires=Date.now()+4200;put('message',notice);}
        else if(Date.now()-lastSeen>6000)render({phase:'unknown'});
    }
    try{
        b=refs[id]=new PalmServiceBridge();
        b.onservicecallback=function(raw){var x;try{x=JSON.parse(raw);}catch(e){}end(x);};
        b.call('luna://local.zeppelin.bridge.service/'+method,'{}');
    }catch(e){end(null);}
}
function sheet(show){$('network').hidden=!show;$(show?'close':'more').focus();}
$('main').onclick=function(){if(d.phase&&d.phase!=='connecting'&&d.phase!=='stopping')call(online()?'stop':'start');};
$('more').onclick=function(){sheet(true);};$('close').onclick=function(){sheet(false);};
['minus','plus','mute'].forEach(function(k,i){$(k).onclick=function(){if(online())call(['down','up','mute'][i]);else put('message','Сначала подключите колонку');};});
$('auto').onclick=function(){
    if(!busy&&d.autoCapable&&typeof d.auto==='boolean')call(d.auto?'autoOff':'autoOn');
};
var nav={main:['main','main','more','minus'],more:['main','more','more','mute'],minus:['minus','main','plus','auto'],plus:['minus','main','mute','auto'],mute:['plus','more','mute','auto'],auto:['auto','mute','auto','auto']};
document.addEventListener('focusin',hint);
document.addEventListener('keydown',function(e){
    var k=e.keyCode,f=document.activeElement.id;
    if(k===461||k===27||k===8){
        if(!$('network').hidden){e.preventDefault();sheet(false);}
        else if(window.webOS&&webOS.platformBack){e.preventDefault();webOS.platformBack();}
        return;
    }
    if(k===13){e.preventDefault();if(!e.repeat)$($('network').hidden?(nav[f]?f:'main'):'close').click();return;}
    if(k>=37&&k<=40){e.preventDefault();$($('network').hidden?(nav[f]||nav.main)[k-37]:'close').focus();}
    if(k===9&&!$('network').hidden)e.preventDefault();
});
$('main').focus();call('status');
setInterval(function(){if(!document.hidden)call('status');},1500);
setInterval(clock,500);
document.addEventListener('visibilitychange',function(){if(!document.hidden)call('status');});
})();
