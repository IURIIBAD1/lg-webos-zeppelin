'use strict';
var Service=require('webos-service');
var http=require('http');
var token=require('./panel-token.json');
var bus=new Service('local.zeppelin.bridge.service');
['status','start','stop','up','down','mute','autoOn','autoOff','indicatorOn','indicatorOff','scan','updates','install','pair0','pair1','pair2','pair3','pair4','pair5'].forEach(function(method){
    bus.register(method,function(message){
        var sent=false;
        function reply(result){ if(!sent){sent=true;message.respond(result);} }
        function error(){reply({returnValue:false,errorText:'Служба Zeppelin недоступна'});}
        if((method==='indicatorOn'||method==='indicatorOff')&&message.sender!=='local.zeppelin.bridge'){error();return;}
        var version=method==='install'&&message.payload?message.payload.version:'';
        if(method==='install'&&(message.sender!=='local.zeppelin.bridge'||typeof version!=='string'||!/^\d{1,5}\.\d{1,5}\.\d{1,5}$/.test(version))){error();return;}
        var r=http.request({hostname:'127.0.0.1',port:18764,path:'/'+method,method:'POST',
            headers:{'Content-Length':version.length,Authorization:'Bearer '+token}},function(res){
            var body='';res.setEncoding('utf8');
            res.on('data',function(text){body+=text;});
            res.on('end',function(){try{reply(JSON.parse(body));}catch(e){error();}});
            res.on('error',error);
        });
        r.setTimeout(method==='status'?2200:9000,function(){r.destroy();error();});
        r.on('error',error);r.end(version);
    });
});
