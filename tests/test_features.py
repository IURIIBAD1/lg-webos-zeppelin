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

    def test_indicator_preference(self):
        import indicator as g
        with tempfile.TemporaryDirectory() as path, patch.object(g,'OFF',Path(path)/'flag'), \
                patch.object(updater,'state',return_value={}),patch.object(panel,'playback',return_value={'phase':'stopped'}), \
                patch.object(dd,'read',return_value={}):
            self.assertTrue(panel.status()['hideLg'])
            for mode in ('Off','Off','On','On'):
                self.assertEqual(panel.action('indicator'+mode)['hideLg'],mode=='On')
                self.assertEqual(g.enabled(),mode=='On')

    def test_indicator_restore(self):
        import indicator as g
        from unittest.mock import Mock
        for enabled,healthy in [(False,True),(True,False)]:
            control=g.Controller()
            proc=control.proc=Mock()
            sock=control.sock=Mock()
            control.ready=True
            with patch.object(g,'enabled',return_value=enabled):
                control.step(healthy)
            sock.close.assert_called_once()
            proc.wait.assert_called_once()
            self.assertFalse(control.ready)
        with patch.object(service.tv,'call',return_value=dict(modelName='OLED77C5RLA',firmwareVersion='other')):
            self.assertFalse(g.supported())

    def test_volume_stale_read(self):
        with patch.object(service.bw,'volume',side_effect=[28,28,29]),patch.object(service.bw,'soap') as setvol:
            self.assertEqual(service.bw.key(115),29)
            setvol.assert_called_once_with('SetVolume',DesiredVolume=58)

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
