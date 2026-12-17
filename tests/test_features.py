"""Offline checks for pairing, identity, network diagnostics and update handling."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
if sys.platform == 'win32':
    sys.modules['fcntl']=types.SimpleNamespace()
import osd, updater
import discovery as dd
import insights as info
import endpoints
with patch.object(endpoints, 'read_pair', return_value=(None,None)):
    import panel, service

UID='uuid:12345678-1000-4321-9000-123456789abc'
DEVICE=dict(tv='10.24.0.10',speaker='10.24.0.11',uid=UID,name='Office')
XML=f"""<root xmlns="urn:schemas-upnp-org:device-1-0"><device>
<deviceType>urn:schemas-upnp-org:device:MediaRenderer:2</deviceType>
<modelName>Zeppelin</modelName><friendlyName>Office</friendlyName><UDN>{UID}</UDN>
<serviceList><service><serviceType>{dd.NS}AVTransport:2</serviceType></service>
<service><serviceType>{dd.NS}RenderingControl:2</serviceType></service></serviceList>
</device></root>""".encode()


class Features(unittest.TestCase):
    def test_require_zeppelin_and_both_services(self):
        def parse(xml):
            return dd.describe(xml, DEVICE['tv'], DEVICE['speaker'])
        self.assertEqual(parse(XML), DEVICE)
        for replacement in (XML.replace(b'Zeppelin',b'Other'), XML.replace(b'AVTransport:2',b'AVTransport:1'),
                            XML.replace(b'uuid:',b''), b'<!DOCTYPE root>'+XML):
            self.assertIsNone(parse(replacement))

    def test_only_sender_location(self):
        peer = DEVICE['speaker']
        self.assertTrue(dd.allowed('http://'+peer+':49000/renderer.xml',peer))
        for url in ('http://10.24.0.5/root.xml','http://name@'+peer+'/root.xml','file://'+peer+'/root.xml'):
            self.assertFalse(dd.allowed(url,peer))

    def test_pair_identity(self):
        moved=dict(DEVICE,speaker='10.24.0.20')
        other=dict(DEVICE,uid='other')
        with patch.object(dd,'search',return_value=[other,moved]):
            self.assertEqual(dd.resolve(DEVICE),moved)
        with patch.object(dd,'search',return_value=[other]):
            self.assertIsNone(dd.resolve(DEVICE))
        with patch.object(dd,'resolve',return_value=moved),patch.object(dd,'read',return_value=DEVICE), \
                patch.object(service,'shutdown',threading.Event()),patch.object(dd,'save') as save:
            self.assertFalse(service.paired())
            self.assertTrue(service.shutdown.is_set())
            save.assert_called_once_with(moved)

    def test_first_pairing_and_busy_lock(self):
        with tempfile.TemporaryDirectory() as td, patch.object(dd,'CONFIG',Path(td)/'devices.json'), \
                patch.object(panel,'RUN',Path(td)),patch.object(panel,'choices',[DEVICE]), \
                patch.object(panel,'scanned',panel.time.monotonic()),patch.object(panel,'task') as job:
            dd.CONFIG.write_text('{}')
            self.assertEqual(endpoints.read_pair(dd.CONFIG),(None,None))
            self.assertEqual(panel.status()['phase'],'unpaired')
            (panel.RUN/'supervisor.json').write_text('{}')
            self.assertFalse(panel.action('pair0')['returnValue'])
            (panel.RUN/'supervisor.json').unlink()
            self.assertFalse(panel.action('pair1')['returnValue'])
            with patch.object(panel.threading,'Thread') as worker:
                try:
                    self.assertTrue(panel.action('pair0')['paired'])
                    worker.return_value.start.assert_called_once()
                    self.assertEqual(dd.read(), DEVICE)
                finally:
                    if panel.gate.locked():panel.gate.release()
                    panel.event.clear()

    def test_language_and_source(self):
        with patch.object(info.tv,'call',return_value={'settings':{'localeInfo':{'locales':{'UI':'ru-RU'}}}}):
            self.assertEqual(info.language(),'ru-RU')
        with patch.object(info.tv,'power',return_value='Screen Saver'):
            self.assertEqual(info.source(),'')
        with patch.object(info.tv,'power',return_value='Active'),patch.object(info.tv,'call',return_value={
                'video':[dict(connected=True,muted=True,appId='unused'),dict(connected=True,appId='vkvideo')]}):
            self.assertEqual(info.source(),'vkvideo')

    def test_wifi(self):
        self.assertEqual(info.wifi({}),{})
        self.assertEqual(info.wifi({'wired':{'state':'up'}}),{'type':'wired'})
        net=info.wifi({'wireless':dict(state='up',frequency=5220,channel=44,signalLevel=-55,ssid='Test',mac='ignored')})
        self.assertEqual(net,dict(type='wifi',frequency=5220,channel=44,signalLevel=-55,ssid='Test'))

    def test_no_fake_loss_or_cumulative_repeat(self):
        h=info.History()
        def add(t,lost,since=1,age=1,late=4):
            h.add(t,dict(phase='streaming',since=since,late=late,reportAge=age,
                         receiver=dict(lost=lost,jitterMs=2.2)))
        add(0,7);add(2,10,late=5);add(4,10,late=5)
        h.add(6,dict(phase='retry'));h.add(8,dict(phase='retry'))
        add(10,8,2);add(12,10,2,age=30)
        row=h.summary(13)
        self.assertEqual((row['loss'],row['breaks'],row['late']),(3,1,1))
        self.assertEqual(row['chart'][-1],3)
        self.assertEqual(h.summary(3615)['chart'],[-1]*60)
        h=info.History()
        add(1,0,age=28)
        self.assertFalse(h.summary(2)['reports'])

    def test_magic_remote_boot_order(self):
        import indicator as g
        with tempfile.TemporaryDirectory() as tmp, patch.object(g,'SYS_INPUT',Path(tmp)):
            def device(index,name):
                path=Path(tmp)/('event'+str(index))/'device'
                path.mkdir(parents=True,exist_ok=True)
                (path/'name').write_text(name+'\n')
            device(2,g.NAMES[0])
            device(3,g.NAMES[1])
            self.assertEqual(g.find_pair(),('event2','event3'))
            device(2,'Bluetooth-audio-source')
            device(3,g.NAMES[0])
            device(4,g.NAMES[1])
            device(5,'LGE M-RCU - Builtin [2]')
            self.assertEqual(g.find_pair(),('event3','event4'))
            device(11,g.NAMES[0])
            self.assertIsNone(g.find_pair())
            device(3,'LGE RCU')
            self.assertEqual(g.find_pair(),('event11','event4'))
            device(4,'LGE M-RCU - Builtin [1] copy')
            self.assertIsNone(g.find_pair())
            with patch.object(g,'supported',return_value=True),patch.object(g.os,'open') as op:
                self.assertEqual(g.run(None),3)
                op.assert_not_called()

    def test_missing_remote_retries_are_bounded(self):
        import indicator as g
        from unittest.mock import Mock
        c=g.Controller()
        with patch.object(g.time,'monotonic',return_value=100):
            for delay in (1,2,4):
                c.proc=Mock(returncode=3)
                c.proc.poll.return_value=3
                c.step(True)
                self.assertEqual(c.next,100+delay)
                self.assertFalse(c.failed)
            c.proc=Mock(returncode=3)
            c.proc.poll.return_value=3
            c.step(True)
            self.assertTrue(c.failed)

    def test_reused_input_node_is_rejected(self):
        import indicator as g
        with patch.object(g,'matches',side_effect=[True,False]),patch.object(g,'bits') as bits:
            self.assertFalse(g.compatible(('event3','event4'),5,6))
            bits.assert_not_called()

    def test_remote_disappears_during_discovery(self):
        import indicator as g
        from unittest.mock import Mock
        with patch.object(g,'supported',return_value=True),patch.object(g,'find_pair',side_effect=FileNotFoundError):
            self.assertEqual(g.run(None),3)
        c=g.Controller()
        c.sock=Mock()
        c.sock.recv.side_effect=ConnectionResetError
        c.proc=Mock(returncode=3)
        c.proc.poll.return_value=3
        self.assertEqual(c.read(),[])
        self.assertIsNone(c.sock)
        c.step(True)
        self.assertEqual(c.discovery_retries,1)
        self.assertFalse(c.failed)

    def test_indicator_forwarding(self):
        import indicator as g
        pack=lambda t,c,v:g.EVENT.pack(42,19,t,c,v)
        held=set()
        others=[c for c in range(1,768) if c not in (114,115)]
        raw=b''.join(pack(1,c,v) for c in others for v in (1,2,0))
        raw+=pack(2,8,1)+pack(3,0,500)+pack(3,1,212)+pack(0,0,0)
        volume=b''.join(pack(1,c,v) for c in (114,115) for v in (1,2,0))
        self.assertEqual(g.split(volume+raw,held),(raw,b'-<+>'))
        self.assertFalse(held)
        with self.assertRaises(OSError):g.split(pack(0,3,0),held)
        g.split(pack(1,103,1)+pack(1,115,1),held)
        self.assertEqual(held,{103})
        with patch.object(g.os,'write') as send:
            g.release_keys(3,held)
            send.assert_called_once_with(3,g.EVENT.pack(0,0,1,103,0)+g.EVENT.pack(0,0,0,0,0))

    def test_indicator_restore(self):
        import indicator as g
        from unittest.mock import Mock
        control=g.Controller()
        proc=control.proc=Mock()
        sock=control.sock=Mock()
        control.ready=True
        control.step(False)
        sock.close.assert_called_once()
        proc.wait.assert_called_once()
        self.assertFalse(control.ready)
        with patch.object(service.tv,'call',return_value=dict(modelName='OLED77C5RLA',firmwareVersion='other')):
            self.assertFalse(g.supported())

    def test_native_volume(self):
        from unittest.mock import MagicMock
        renderer=service.bw
        response=MagicMock()
        response.__enter__.return_value.read.return_value=b'true'
        with patch.object(renderer.DIRECT,'open',return_value=response) as post,patch.object(renderer,'soap') as soap:
            with patch.object(renderer,'volume',side_effect=[28,28,29]):
                self.assertEqual(renderer.key(115),29)
            req=post.call_args.args[0]
            self.assertEqual(req.get_method(),'POST')
            self.assertTrue(req.full_url.endswith('/api/setData'))
            self.assertEqual(json.loads(req.data),dict(path='player:volume',role='value',value={'type':'i32_','i32_':29}))
            post.assert_called_once()
            soap.assert_not_called()
            for v in [True,None,-1,51]:
                with self.assertRaises(ValueError):renderer.set_volume(v)
            response.__enter__.return_value.read.return_value=b'false'
            with self.assertRaises(RuntimeError):renderer.set_volume(29)

    def test_volume_steps_and_limits(self):
        renderer=service.bw
        for start in range(51):
            for code,delta in [(114,-1),(115,1)]:
                dest=min(50,max(0,start+delta))
                with patch.object(renderer,'volume',side_effect=[start,dest]),patch.object(renderer,'set_volume') as send:
                    self.assertEqual(renderer.key(code),dest)
                    if start==dest:send.assert_not_called()
                    else:send.assert_called_once_with(dest)
        with patch.object(renderer,'volume',side_effect=[28,29]),patch.object(renderer,'set_volume',side_effect=TimeoutError) as send:
            self.assertEqual(renderer.key(115),29)
            send.assert_called_once_with(29)

    def test_volume_wait_keeps_remote_alive(self):
        import time,os
        from unittest.mock import Mock
        remote=service.remote
        cancel=threading.Event()
        entered=threading.Event()
        resume=threading.Event()
        failed=threading.Event()
        relay=Mock(ready=True,failed=False)
        relay.read.return_value=[(115,1)]
        def speaker(code):
            entered.set()
            resume.wait(4)
            raise RuntimeError('temporary mismatch')
        def report(kind,value):
            if kind=='volume_error':failed.set()
        def choose(*args):
            time.sleep(.025)
            return ([relay.sock] if not entered.is_set() else [],[],[])
        with patch.object(remote.indicator,'Controller',return_value=relay), \
                patch.object(remote,'open_remotes',side_effect=lambda:[os.open(os.devnull,os.O_RDONLY)]), \
                patch.object(remote.select,'select',side_effect=choose),patch.object(remote.renderer,'key',side_effect=speaker):
            thread=threading.Thread(target=remote.listen,args=(cancel,lambda:True,report,lambda:True),daemon=True)
            thread.start()
            try:
                self.assertTrue(entered.wait(2))
                time.sleep(1.7)
                self.assertGreater(relay.step.call_count,10)
                self.assertTrue(all(c.args==(True,) for c in relay.step.call_args_list))
                resume.set()
                self.assertTrue(failed.wait(2))
                time.sleep(.1)
                relay.close.assert_not_called()
            finally:
                resume.set()
                cancel.set()
                thread.join(2)
            relay.close.assert_called_once()
            self.assertFalse(thread.is_alive())

    def test_volume_toast(self):
        for v in (0,1,25,50):
            self.assertIn(str(v)+' / 50',osd.level(v))
        for v in (-1,51,None,True):
            with self.assertRaises(ValueError):osd.level(v)
        with patch.object(service.osd,'show') as show:
            service.log('volume',17)
            show.assert_called_once_with(17)

    def test_update_requires_exact_offer(self):
        with patch.object(panel.monitor,'data',{'update':{'state':'new','version':'2.4.0'}}), \
                patch.object(updater,'launch') as launch, patch.object(updater,'state',return_value={}):
            self.assertFalse(panel.action('install','2.4.1')['returnValue'])
            launch.assert_not_called()
        with patch.object(updater.tv,'call',return_value={'appId':'other'}):
            with self.assertRaises(ValueError):updater.launch('2.4.0')
        with self.assertRaises(ValueError):updater.launch(info.VERSION)

    def test_failed_release_prevents_install(self):
        with patch.object(info,'check_release',return_value=dict(state='current',version=info.VERSION)):
            with self.assertRaises(ValueError):updater.apply('2.4.0')
        with self.assertRaises(ValueError):
            updater.AssetRedirect().redirect_request(None,None,302,'',{},'http://example.org/file')

    def test_floating_meter(self):
        with patch.object(osd.tv,'call') as launch:
            osd.render(17,False,2000)
            osd.render(16,False,2150)
            self.assertEqual([x.kwargs['params']['value'] for x in launch.call_args_list],[17,16])
            self.assertTrue(all(x.kwargs['id']=='local.zeppelin.volume' for x in launch.call_args_list))
            with self.assertRaises(ValueError):osd.render(51,False,2200)
            self.assertEqual(launch.call_count,2)

    def test_release_semver(self):
        self.assertEqual(info.update_status({'tag_name':'v2.10.0'})['state'],'new')
        self.assertEqual(info.update_status({'tag_name':'v2.0.0'})['state'],'ahead')
        self.assertEqual(info.update_status({'tag_name':'v'+info.VERSION}),
                         {'state':'current','version':info.VERSION})
        with self.assertRaises(ValueError):
            info.update_status({'tag_name':'v2.1.2','draft':True})
        with self.assertRaises(ValueError):
            info.update_status({'tag_name':'v2.4.0','prerelease':True})


if __name__=='__main__':
    unittest.main()
