"""Offline receiver position, session ownership and reconnect policy tests."""
from contextlib import ExitStack
from pathlib import Path
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
if sys.platform=='win32':sys.modules['fcntl']=types.SimpleNamespace()
import endpoints
with patch.object(endpoints,'read_pair',return_value=('192.0.2.10','192.0.2.20')):
    import service, lagwatch as lag


def session():
    return types.SimpleNamespace(first=100.,last=130.,last_signal=130.,n=7500,
        uri='rtsp://192.0.2.10:12345/live-test',transport='UDP',done=threading.Event(),
        lag=lag.Monitor(),lag_checked=0.,lag_logged=False,lag_blocked=False,
        network_clock=None,rr_time=130.)


class Timing(unittest.TestCase):
    def simulate(self, lag_seconds, frozen=False, phase=.05, uri=None, rtt=.018, deficit=0):
        live=session()
        now=130+phase
        def advance(delta):
            nonlocal now
            now+=delta
            live.last=live.last_signal=now
            live.n=round((now-live.first)*250)-deficit
            if deficit:
                live.last_stall=live.first+14
                live.rate_window=tuple((now-i, live.n-i*250) for i in range(5,-1,-1))
        def fetch():
            stamp=now-live.first-lag_seconds
            advance(rtt)
            return {'TrackURI':uri or live.uri,'RelTime':'0:00:%02d'%(20 if frozen else int(stamp))}
        wait=types.SimpleNamespace(wait=advance)
        advance(0)
        with patch.object(lag.time,'monotonic',side_effect=lambda:now):
            return lag.measure(live,fetch,wait,True)

    def test_seconds(self):
        self.assertEqual(lag.seconds('2:10:30.000'),7830)
        for malformed in ('NOT_IMPLEMENTED',None,'01:60:00','1:01:90','0:00:12.9','-1:00:00'):
            with self.assertRaises(ValueError):lag.seconds(malformed)

    def test_two_measured_sessions_at_different_poll_phases(self):
        for phase in (.01,.18,.39,.66,.89):
            for delay,expected in ((.169,'normal'),(1.705,'high')):
                state,estimate=self.simulate(delay,phase=phase)
                self.assertEqual(state,expected)
                self.assertAlmostEqual(estimate,delay,delta=.13)

    def test_bad_readings(self):
        self.assertEqual(self.simulate(1.7,frozen=True)[0],'unknown')
        self.assertEqual(self.simulate(6.7)[0],'unknown')
        self.assertEqual(self.simulate(1.2)[0],'unknown')
        with self.assertRaises(ValueError):self.simulate(1.7,uri='another')
        with self.assertRaises(ValueError):self.simulate(1.7,rtt=.5)

    def test_inactive_or_gap(self):
        for key,val in [('first',126.),('last_signal',122.),('n',6000),('last',128.)]:
            live=session()
            setattr(live,key,val)
            self.assertFalse(lag.valid(live,130.))
        live=session()
        live.done.set()
        self.assertFalse(lag.valid(live,130.))

    def test_old_tcp_stall_does_not_disable_measurement(self):
        for offset,expected in ((.21,'normal'),(1.84,'high')):
            result,measured=self.simulate(offset,deficit=89)
            self.assertEqual(result,expected)
            self.assertAlmostEqual(measured,offset,delta=.13)

    def test_recent_stall_and_unstable_rate_are_rejected(self):
        live=session()
        live.n-=89
        live.rate_window=tuple((130-i,live.n-250*i) for i in range(5,-1,-1))
        live.last_stall=128.
        self.assertFalse(lag.valid(live,130.))
        live.last_stall=122.
        self.assertTrue(lag.valid(live,130.))
        live.rate_window=live.rate_window[:-1]+((129.7,live.n),)
        self.assertFalse(lag.valid(live,130.))
        live.rate_window=()
        self.assertFalse(lag.valid(live,130.))

    def test_repeat_and_reset(self):
        for middle in ('normal','unknown'):
            m=lag.Monitor()
            m.observe('high',1.68,25.)
            self.assertEqual(m.result[0],'high')
            m.observe(middle,None,32.)
            m.observe('high',1.68,39.)
            self.assertEqual(m.result[0],'high')
            m.observe('high',1.72,46.)
            self.assertEqual(m.result[0],'confirmed')
        for lag2,when in [(2.4,32.),(1.71,26.),(1.71,50.)]:
            m=lag.Monitor()
            m.observe('high',1.68,25.)
            m.observe('high',lag2,when)
            self.assertNotEqual(m.result[0],'confirmed')

    def test_boot_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'budget.json'
            self.assertTrue(lag.reserve(path,15))
            self.assertFalse(lag.reserve(path,194))
            self.assertTrue(lag.reserve(path,615))
            self.assertFalse(lag.reserve(path,1214))
            self.assertTrue(lag.reserve(path,1215))
            self.assertTrue(lag.reserve(path,2400))
            self.assertTrue(lag.reserve(path,3616))
            path.write_text('broken')
            self.assertFalse(lag.reserve(path,5000))


class Recovery(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.live=session()
        self.cancel=threading.Event()
        self.live.lag.observe('high',1.705,122.)
        self.live.lag.observe('high',1.671,129.)
        root=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.multiple(service,RUN=root,halted=False,confirmed=130.,
            guard=service.connection.Guard(root),prefer_clock=False,tcp_failed=False,
            session=(self.live,self.cancel,None),pending_transport=None,awaiting_normal=False))
        stack.enter_context(patch.object(service.time,'monotonic',return_value=130.))
        self.owns=stack.enter_context(patch.object(service.tv,'owns',return_value=True))
        stack.enter_context(patch.object(service.tv,'power',return_value='Active'))
        stack.enter_context(patch.object(service.tv,'adjust'))
        self.source=stack.enter_context(patch.object(service.bw,'source',return_value=self.live.uri))
        self.state=stack.enter_context(patch.object(service.bw,'state',return_value='PLAYING'))
        stack.enter_context(patch.object(service,'preferred_transport',return_value='UDP'))
        self.log=stack.enter_context(patch.object(service,'log'))

    def test_confirmation_drives_service_restart(self):
        with patch.object(service,'finish') as stop,patch.object(service,'status') as status:
            self.assertEqual(service.tick(),.5)
            stop.assert_called_once()
            status.assert_called_once_with('retry')
        self.assertTrue(service.awaiting_normal)
        self.log.assert_called_with('lag_reconnect','UDP 1671 ms')
        self.assertFalse(service.check_lag(self.live))

    def test_owner_race(self):
        self.source.return_value='other'
        self.assertFalse(service.check_lag(self.live))
        self.assertFalse((service.RUN/'lag-restarts.json').exists())

    def confirm_at(self,now,delay=1.84):
        x=self.live
        x.last=x.last_signal=now
        x.n=round((now-x.first)*250)
        x.lag.observe('high',delay,now-7.)
        x.lag.observe('high',delay,now)
        with patch.object(service.time,'monotonic',return_value=now):
            return service.check_lag(x)

    def test_three_independent_incidents_within_an_hour(self):
        # Replay relative gaps between three confirmed delays on one boot.
        with patch.object(service.VK_TCP_FLAG.__class__,'is_file',return_value=True):
            for now,offset in ((130.,1.670),(820.,1.717),(2690.,1.847)):
                self.assertTrue(self.confirm_at(now,offset))
                self.assertTrue(service.prefer_clock)
                self.live.lag.result=('normal',.12,now+20)
                with patch.object(service.time,'monotonic',return_value=now+20):
                    self.assertFalse(service.check_lag(self.live))
                self.assertFalse(service.awaiting_normal)

    def test_deferred_rechecks_without_normal_sample(self):
        self.assertTrue(lag.reserve(service.RUN/'lag-restarts.json',115))
        self.assertFalse(self.confirm_at(130))
        self.assertTrue(self.live.lag_blocked)
        self.assertFalse(self.confirm_at(150))
        with patch.object(service.time,'monotonic',return_value=310):
            self.assertFalse(service.check_lag(self.live))  # stale confirmation
        self.assertTrue(self.confirm_at(320))

    def test_no_fast_repeat_when_recovery_unknown(self):
        self.assertTrue(self.confirm_at(130))
        self.assertFalse(self.confirm_at(340))
        self.assertTrue(self.confirm_at(750))

    def test_deferred_owner_changes(self):
        self.assertTrue(lag.reserve(service.RUN/'lag-restarts.json',115))
        self.assertFalse(self.confirm_at(130))
        self.source.return_value='other'
        self.assertFalse(self.confirm_at(350))

    def test_no_reconnect_on_bad_control(self):
        self.state.side_effect=TimeoutError
        self.assertFalse(service.check_lag(self.live))

    def test_no_reconnect_after_stop(self):
        self.cancel.set()
        self.assertFalse(service.check_lag(self.live))

    def test_stale(self):
        self.live.lag.result=('confirmed',1.7,120.)
        self.assertFalse(service.check_lag(self.live))

    def test_multiple_sessions_end_to_end(self):
        # Drive the actual sampler, supervisor decision, release and new session
        # through fake speaker and LG interfaces. No audio devices or network.
        from unittest.mock import Mock
        import math
        current=[130.]
        def advance(delta):
            current[0]+=delta
            live=service.session[0]
            live.n=round((current[0]-live.first)*250)
            live.last=live.last_signal=live.rr_time=current[0]
        def attach(transport):
            obj=session()
            obj.uri='rtsp://192.0.2.10:12345/live-%d'%len(created)
            obj.transport=transport
            obj.first=current[0]
            obj.close=Mock()
            obj.reason=''
            created.append(obj)
            service.session=(obj,threading.Event(),Mock())
            self.source.return_value=obj.uri
        def cycle(offset):
            # Realistic 4 ms packet cadence and coarse GetPositionInfo.
            live=service.session[0]
            def read():
                n=int(math.floor(current[0]-live.first-offset))
                advance(.012)
                return dict(TrackURI=live.uri,RelTime='%d:%02d:%02d'%(n//3600,n//60%60,n%60))
            wait=types.SimpleNamespace(wait=advance)
            state,estimate=lag.measure(live,read,wait,True)
            live.lag.observe(state,estimate,current[0])
            service.tick()
        created=[]
        with ExitStack() as stack:
            stack.enter_context(patch.object(service.time,'monotonic',side_effect=lambda:current[0]))
            for obj,name in [(service.tv,'read'),(service.tv,'eligible'),(service,'paired'),(service.guard,'poll')]:
                stack.enter_context(patch.object(obj,name,return_value=True))
            for name in ('status','current_volume','restoring'):
                stack.enter_context(patch.object(service,name))
            stack.enter_context(patch.object(service,'verified_until',0.))
            stack.enter_context(patch.object(service,'begin',side_effect=attach))
            stop=stack.enter_context(patch.object(service.bw,'stop'))
            service.session=None
            service.tick()
            advance(20)
            cycle(.169)
            advance(12)
            cycle(.16)
            stop.assert_not_called()
            # New stream starts late. First high reading leaves playback intact.
            service.finish()
            stop.reset_mock()
            service.tick()
            advance(20)
            cycle(1.705)
            stop.assert_not_called()
            advance(4)
            cycle(1.68)
            self.assertIsNone(service.session)
            stop.assert_called_once_with(created[1].uri)
            created[1].close.assert_called_once()
            self.assertTrue(service.awaiting_normal)
            service.tick()
            self.assertEqual(len(created),3)
            advance(20)
            cycle(.169)
            self.assertFalse(service.awaiting_normal)
            # Another incident inside the budget cannot interrupt the new session.
            advance(12)
            cycle(1.70)
            advance(4)
            cycle(1.69)
            stop.assert_called_once()
            self.assertTrue(created[2].lag_blocked)
            advance(12)
            cycle(.17)
            self.assertFalse(created[2].lag_blocked)
            self.assertIs(service.session[0],created[2])

    def test_no_loop_and_recheck(self):
        service.awaiting_normal=True
        self.assertFalse(service.check_lag(self.live))
        self.assertTrue(self.live.lag_blocked)
        self.live.lag.result=('normal',.169,130.)
        self.assertFalse(service.check_lag(self.live))
        self.assertFalse(service.awaiting_normal)
        self.assertFalse(self.live.lag_blocked)
        self.log.assert_called_with('lag_recovered','UDP 169 ms')


if __name__=='__main__':unittest.main(verbosity=2)
