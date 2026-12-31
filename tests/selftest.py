"""Offline deterministic tests, no network, no device changes."""
import random,struct,sys,types,tempfile,unittest
from pathlib import Path
from unittest.mock import patch, Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import endpoints
endpoints.read_pair = lambda _: ('192.0.2.10', '192.0.2.20')  # Offline fixture only
if sys.platform=='win32':sys.modules['fcntl']=types.SimpleNamespace()
import pcmstream,remote,renderer,tvroute,service

class Test(unittest.TestCase):
    def test_manual_sync_keeps_stream_and_survives_repair(self):
        state={'soundOutput':'tv_speaker','avSyncBypassInput':'on','avSyncSpdif':0}
        def get(keys,dim=None):
            return {k:state[k] for k in keys},(tvroute.OUTPUT if 'soundOutput' in keys else tvroute.MEDIA)
        def set_value(k,v,dim):
            state[k]=v
        live=Mock(last=130.,rr_time=130.,transport='UDP',network_clock=None,uri='tv',manual_logged=False)
        live.done.is_set.return_value=False
        with tempfile.TemporaryDirectory() as td, \
                patch.multiple(tvroute,JOURNAL=Path(td)/'restore.json',manual_sync=None,
                    actual=lambda:state['soundOutput'],values=get,setone=set_value,power=lambda:'Active'), \
                patch.multiple(service,session=(live,None,None),halted=False,guard=Mock(),status=Mock(),
                    switch_transport=Mock(return_value=False),check_lag=Mock(return_value=False),
                    current_volume=Mock(),log=Mock(),RUN=Path(td)), \
                patch.object(service.bw,'state',return_value='PLAYING'),patch.object(service.bw,'source',return_value='tv'), \
                patch.object(service,'finish') as stop,patch('time.sleep'),patch('time.monotonic',return_value=130.), \
                patch.object(tvroute,'wanted',return_value='-45'):
            tvroute.acquire()
            for key,val in [('avSyncSpdif',60),('avSyncBypassInput','on')]:
                state[key]=val
                self.assertEqual(service.tick(),2)
                self.assertEqual(state[key],val)
                self.assertTrue(tvroute.owns())
                self.assertFalse(service.halted)
            stop.assert_not_called()
            self.assertTrue(tvroute.restore())
            self.assertEqual(state,{'soundOutput':'tv_speaker','avSyncBypassInput':'on','avSyncSpdif':60})
            tvroute.acquire()
            self.assertEqual(tvroute.target(),{'avSyncSpdif':60,'avSyncBypassInput':'on'})
            state['soundOutput']='external_arc'
            service.tick()
            stop.assert_called_once()
            self.assertTrue(service.halted)

    def test_automatic_transport_and_fallback(self):
        with tempfile.TemporaryDirectory() as td,patch.multiple(service,VK_TCP_FLAG=Path(td)/'enable',
                tcp_failed=False,prefer_clock=False),patch.object(tvroute,'call') as app:
            service.VK_TCP_FLAG.touch()
            for name in ('vkvideo',tvroute.KP):
                app.return_value={'appId':name}
                self.assertEqual(service.preferred_transport(),'TCP')
            service.tcp_failed=True
            self.assertEqual(service.preferred_transport(),'UDP')
            app.return_value={'appId':'youtube.leanback.v4'}
            self.assertEqual(service.preferred_transport(),'UDP')
            service.prefer_clock=True
            self.assertEqual(service.preferred_transport(),'TCP')
            service.tcp_failed=True
            self.assertEqual(service.preferred_transport(),'UDP')

    def test_out_of_range_sync_never_adopted(self):
        for val in (-101,61,False,'15.2',None):
            self.assertFalse(tvroute.valid_sync(dict(avSyncBypassInput='off',avSyncSpdif=val)))

    def test_video_profiles_and_restore(self):
        state={'soundOutput':'tv_speaker','avSyncBypassInput':'on','avSyncSpdif':'0'}
        orig=state.copy()
        def get(keys,dim=None):
            return {k:state[k] for k in keys},(tvroute.OUTPUT if 'soundOutput' in keys else tvroute.MEDIA)
        video=dict(connected=True,connectedSource='VDEC',muted=False,appId=tvroute.KP)
        with tempfile.TemporaryDirectory() as d,patch.object(tvroute,'JOURNAL',Path(d)/'state.json'),patch.object(tvroute,'values',get),patch.object(tvroute,'actual',lambda:state['soundOutput']),patch.object(tvroute,'setone',lambda k,v,dim:state.update({k:v})),patch('time.sleep'),patch.object(tvroute,'vo',return_value=900) as offset,patch.object(tvroute,'call',return_value={'video':[video]}):
            tvroute.acquire()
            self.assertEqual(state['avSyncSpdif'],'-45')
            self.assertTrue(tvroute.owns())
            offset.return_value=625
            tvroute.adjust()
            self.assertEqual(state['avSyncSpdif'],'-45')
            video['appId']='youtube.leanback.v4'
            offset.return_value=325
            tvroute.adjust()
            self.assertEqual(state['avSyncSpdif'],'-100')
            video['appId']=tvroute.KP
            offset.return_value=900
            tvroute.adjust()
            self.assertEqual(state['avSyncSpdif'],'-45')
            self.assertTrue(tvroute.restore())
            self.assertEqual(state,orig)
    def test_rtcp(self):
        body=struct.pack('!II',9,123)+b'\x08\x00\x00\x02'+struct.pack('!IIII',23456,96,0,0)
        packet=struct.pack('!BBH',129,201,len(body)//4)+body
        self.assertEqual(pcmstream.receiver_report(packet,123),dict(fraction=3.12,lost=2,extSeq=23456,jitterMs=2.0))
        self.assertIsNone(pcmstream.receiver_report(packet,11))
        self.assertIsNone(pcmstream.receiver_report(packet[:-1],123))
    @patch.object(service.time, 'monotonic', return_value=100.0)
    def test_loss_of_control_does_not_stop_media(self, clock):
        live=Mock(last=service.time.monotonic(),rr_time=0.,transport='UDP',network_clock=None)
        live.done.is_set.return_value=False
        with patch.object(service,'session',(live,None,None)), patch.object(service,'confirmed',service.time.monotonic()),patch.object(service.tv,'power',return_value='Active'),patch.object(service.tv,'owns',return_value=True),patch.object(service.bw,'source',side_effect=TimeoutError),patch.object(service,'status') as state,patch.object(service,'log'):
            self.assertEqual(service.tick(),2)
            state.assert_called_once_with('degraded',live)
            # The sender stays active while both control and RTCP go quiet.
            clock.return_value += 45
            live.last = clock.return_value
            self.assertRaises(TimeoutError,service.tick)
    def test_wire(self):
        rand=random.Random(137)
        values=[-8388608,-65537,-256,-1,0,1,255,256,65535,8388607]+[rand.randrange(-2**23,2**23) for _ in range(96000)]
        raw=b''.join(struct.pack('<i',v<<8) for v in values)
        wire=pcmstream.pack24(raw)
        self.assertEqual(len(wire),len(values)*3)
        self.assertEqual(values,[int.from_bytes(wire[i:i+3],'big',signed=True) for i in range(0,len(wire),3)])
        self.assertEqual(1152,len(pcmstream.pack24(bytes(1536))))
        self.assertRaises(ValueError,pcmstream.pack24,b'x')
        self.assertEqual(0,struct.unpack_from('!I',pcmstream.report(3,0,2**32),24)[0])
    def test_remote(self):
        f=remote.Filter()
        self.assertTrue(f.process(115,1,1))
        self.assertFalse(f.process(115,1,1.04))
        self.assertFalse(f.process(115,0,1.3))
        self.assertTrue(f.process(114,2,1.4))
        self.assertFalse(f.process(114,2,1.5))
        self.assertFalse(f.process(113,2,2))
        self.assertFalse(f.process(116,1,2))
    def test_playback_ownership(self):
        with patch.object(renderer,'source',return_value='another'),patch.object(renderer,'soap') as control:
            renderer.stop('ours')
            control.assert_not_called()
        with patch.object(renderer,'available',return_value=False),patch.object(renderer,'soap') as control:
            self.assertRaises(RuntimeError,renderer.start,'ours')
            control.assert_not_called()
    def test_route_errors(self):
        state={'soundOutput':'tv_speaker','avSyncBypassInput':'on','avSyncSpdif':'0'}
        orig=state.copy()
        def get(keys,dim=None):
            return {k:state[k] for k in keys},(tvroute.OUTPUT if 'soundOutput' in keys else tvroute.MEDIA)
        def set_value(k,v,dim):
            if k=='avSyncSpdif' and v=='-100':raise RuntimeError('failed write')
            state[k]=v
        with tempfile.TemporaryDirectory() as d,patch.object(tvroute,'JOURNAL',Path(d)/'state.json'),patch.object(tvroute,'values',get),patch.object(tvroute,'actual',lambda:state['soundOutput']),patch.object(tvroute,'setone',set_value),patch('time.sleep'):
            self.assertRaises(RuntimeError,tvroute.acquire)
            self.assertTrue(tvroute.JOURNAL.exists())
            self.assertTrue(tvroute.restore())
            self.assertEqual(orig,state)
            self.assertFalse(tvroute.JOURNAL.exists())
            with patch.object(tvroute,'setone',lambda k,v,dim:state.update({k:v})):
                tvroute.acquire()
                self.assertTrue(tvroute.owns())
                state['soundOutput']='external_arc'
                tvroute.restore()
                self.assertEqual(state,{**orig,'soundOutput':'external_arc'})
    def test_power_and_reconnect(self):
        with patch.object(service.tv,'power',side_effect=['Suspend','Active','Active']),patch.object(service.tv,'read'),patch.object(service.tv,'eligible',return_value=True),patch.object(service.guard,'poll',side_effect=[False,True]),patch.object(service,'finish') as stop,patch.object(service,'begin') as start,patch.object(service,'status'),patch.object(service,'session',object()):
            service.tick()
            stop.assert_called_once()
            service.session=None
            service.tick()
            start.assert_not_called()
            service.tick()
            start.assert_called_once()
if __name__=='__main__':unittest.main(verbosity=2)
