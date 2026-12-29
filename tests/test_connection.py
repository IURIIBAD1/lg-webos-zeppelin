"""Offline receiver scenarios. Never contact an actual speaker."""
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
if sys.platform=='win32':
    sys.modules['fcntl']=types.SimpleNamespace()
import endpoints
with patch.object(endpoints,'read_pair',return_value=('192.0.2.10','192.0.2.20')):
    import connection as c, service

URI='rtsp://192.0.2.10:54670/live-aabbccddee77'

class Test(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root=Path(directory.name)
        self.g=c.Guard(self.root)
        def mock(obj,name,value):
            p=patch.object(obj,name,return_value=value)
            self.addCleanup(p.stop)
            return p.start()
        self.clock=mock(c.time,'monotonic',100.)
        self.uri=mock(c.bw,'source',URI)
        self.transport=mock(c.bw,'state','PLAYING')
        self.player=mock(c.bw,'player',{'state':'playing'})
        self.position=mock(c.bw,'position',{'TrackURI':URI})
        self.inputs=mock(c,'inputs',(['upnp'],True))
        self.soap=mock(c.bw,'soap',None)
        self.allowed=Mock(return_value=True)
        self.g.remember(URI)

    def poll(self):
        self.clock.return_value+=5
        return self.g.poll(self.allowed)

    def test_restart_after_orphan(self):
        self.g=c.Guard(self.root)
        self.assertFalse(self.poll())
        self.assertEqual(self.g.reason,'previous')
        self.soap.assert_not_called()
        self.assertFalse(self.poll())
        self.assertEqual(self.g.reason,'closing')
        self.soap.assert_called_once_with('Stop')
        self.poll()
        self.poll()
        self.soap.assert_called_once()
        self.transport.return_value='STOPPED'
        self.player.return_value={'state':'stopped'}
        self.assertTrue(self.poll())
        self.g.connected()
        self.assertEqual(self.g.events[-1][1],'recovered')

    def test_paused_previous_tv(self):
        self.transport.return_value='PAUSED_PLAYBACK'
        self.player.return_value={'state':'paused'}
        self.poll()
        self.poll()
        self.soap.assert_called_once_with('Stop')

    def test_new_uri_on_same_tv_not_ours(self):
        self.uri.return_value=URI[:-1]+'1'
        for _ in range(3):self.assertFalse(self.poll())
        self.soap.assert_not_called()
        self.assertEqual(self.g.reason,'upnp')

    def test_paired_speaker_change(self):
        with patch.object(c.bw,'BW','192.0.2.21'):
            self.poll()
            self.poll()
        self.soap.assert_not_called()

    def test_active_other_source(self):
        for name in c.SOURCES[:-1]:
            self.inputs.return_value=([name,'upnp'],True)
            self.poll()
            self.poll()
            self.assertEqual(self.g.reason,name)
        self.soap.assert_not_called()

    def test_idle_upnp_with_active_bluetooth(self):
        self.transport.return_value='STOPPED'
        self.player.return_value={'state':'stopped'}
        self.inputs.return_value=(['bluetooth'],False)
        self.assertFalse(self.poll())
        self.assertEqual(self.g.reason,'bluetooth')
        self.soap.assert_not_called()

    def test_unknown_input_or_standby(self):
        self.inputs.return_value=([],False)
        self.poll()
        self.poll()
        self.inputs.return_value=([],True)
        self.allowed.return_value=False
        self.poll()
        self.poll()
        self.soap.assert_not_called()

    def test_final_guard_input_changed(self):
        self.poll()
        self.inputs.side_effect=[(['upnp'],True),(['bluetooth'],True)]
        self.poll()
        self.soap.assert_not_called()

    def test_final_guard_uri_changed(self):
        self.poll()
        self.uri.side_effect=[URI,URI,'another']
        self.poll()
        self.soap.assert_not_called()

    def test_expired_sample(self):
        self.poll()
        self.clock.return_value+=21
        self.poll()
        self.soap.assert_not_called()

    def test_empty_player_needs_two_samples_and_final_read(self):
        self.transport.return_value='STOPPED'
        self.player.return_value={}
        self.uri.return_value=''
        self.inputs.return_value=([],True)
        self.assertFalse(self.poll())
        self.assertFalse(self.g.start_ready())
        self.assertTrue(self.poll())
        self.assertTrue(self.g.start_ready())
        self.inputs.return_value=(['airplay'],True)
        self.assertRaises(RuntimeError,c.bw.start,'new',self.g.start_ready)
        self.soap.assert_not_called()

    def idle_pause(self, uri=URI):
        self.transport.return_value='PAUSED_PLAYBACK'
        self.player.return_value={'state':'stopped'}
        self.inputs.return_value=([],True)
        self.uri.return_value=uri
        self.position.return_value={'TrackURI':uri}

    def test_idle_previous_after_ineffective_stop(self):
        self.idle_pause()
        self.g.attempted=URI
        self.assertFalse(self.poll())
        self.assertTrue(self.poll())
        new=URI[:-1]+'3'
        self.uri.side_effect=[URI,new]
        c.bw.start(new,self.g.start_ready,self.g.remember)
        self.assertEqual([x.args[0] for x in self.soap.call_args_list],['SetAVTransportURI','Play'])
        self.assertTrue(self.g.ours(new))
        self.g.connected()
        self.assertEqual([x[1] for x in self.g.events],['previous','replacing','recovered'])

    def test_idle_empty_after_clear(self):
        self.idle_pause('')
        self.assertFalse(self.poll())
        self.assertTrue(self.poll())
        self.assertTrue(self.g.start_ready())
        self.assertFalse(self.g.start_ready())

    def test_foreign_pause_or_track(self):
        for uri,track in [(URI+'x',URI+'x'),(URI,'other'),('','other'),('',None)]:
            self.idle_pause(uri)
            self.position.return_value={'TrackURI':track}
            self.assertFalse(self.poll())
            self.assertFalse(self.poll())
            self.assertFalse(self.g.start_ready())
        self.soap.assert_not_called()

    def test_idle_incomplete_active_or_cancelled(self):
        self.idle_pause()
        for response in (([],False),(['upnp'],True),(['bluetooth'],True)):
            self.inputs.return_value=response
            self.assertFalse(self.poll())
            self.assertFalse(self.poll())
        self.inputs.return_value=([],True)
        self.allowed.return_value=False
        self.assertFalse(self.poll())
        self.assertFalse(self.poll())
        self.soap.assert_not_called()

    def test_changed_during_idle_preflight(self):
        for change in ('source','track','state','player','input','stale'):
            self.idle_pause()
            self.assertFalse(self.poll())
            self.assertTrue(self.poll())
            if change=='source':self.uri.return_value='other'
            if change=='track':self.position.return_value={'TrackURI':'other'}
            if change=='state':self.transport.return_value='STOPPED'
            if change=='player':self.player.return_value={'state':'playing'}
            if change=='input':self.inputs.return_value=(['airplay'],False)
            if change=='stale':self.clock.return_value+=11
            self.assertRaises(RuntimeError,c.bw.start,'new',self.g.start_ready)
            self.soap.assert_not_called()

    def test_recheck_after_receiver_timeout(self):
        self.idle_pause()
        self.assertFalse(self.poll())
        self.assertTrue(self.poll())
        self.position.side_effect=TimeoutError
        self.assertRaises(TimeoutError,c.bw.start,'new',self.g.start_ready)
        self.soap.assert_not_called()
        self.position.side_effect=None
        self.assertFalse(self.poll())
        self.assertTrue(self.poll())
        self.assertTrue(self.g.start_ready())

    def test_transition_does_not_take_over(self):
        self.transport.return_value='TRANSITIONING'
        self.poll()
        self.poll()
        self.assertEqual(self.g.reason,'starting')
        self.soap.assert_not_called()

    def test_ready_and_foreign_pause(self):
        self.transport.return_value='STOPPED'
        self.player.return_value={'state':'paused'}
        self.uri.return_value='another'
        self.inputs.return_value=([],True)
        self.assertFalse(self.poll())
        self.assertEqual(self.g.reason,'paused')
        self.player.return_value={'state':'stopped'}
        self.assertTrue(self.poll())
        self.soap.assert_not_called()

    def test_history_private_and_bounded(self):
        for _ in range(14):
            self.g.note('offline')
            self.g.note('timeout')
            self.g.note('timeout')
        stored=c.Guard(self.root)
        self.assertEqual(len(stored.events),20)
        self.assertEqual([x[1] for x in stored.events],['offline','timeout']*10)
        for file in self.root.iterdir():
            self.assertNotIn(URI,file.read_text())
        self.g.owner.write_text('broken')
        self.assertFalse(self.g.ours(URI))
        self.g.history.write_text('null')
        self.assertEqual(c.Guard(self.root).events,[])

    def test_tick_does_not_replace_other_stream(self):
        self.inputs.return_value=(['spotify'],True)
        with patch.object(service,'guard',self.g),patch.object(service,'session',None), \
                patch.object(service.tv,'power',return_value='Active'),patch.object(service.tv,'read'), \
                patch.object(service.tv,'eligible',return_value=True),patch.object(service.tv,'JOURNAL',self.root/'none'), \
                patch.object(service,'paired',return_value=True),patch.object(service,'RUN',self.root), \
                patch.object(service,'connect') as connect:
            self.assertEqual(service.tick(),5)
            data=json.loads((self.root/'status.json').read_text())
            self.assertEqual((data['phase'],data['busyReason']),('speaker_busy','spotify'))
            connect.assert_not_called()
            self.soap.assert_not_called()

if __name__=='__main__':
    unittest.main()
