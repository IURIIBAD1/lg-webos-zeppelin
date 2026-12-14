from unittest.mock import patch
from pathlib import Path
import tempfile,sys,types
if sys.platform=="win32":sys.modules['fcntl']=types.SimpleNamespace()
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import endpoints
endpoints.read_pair = lambda _: ('192.0.2.10', '192.0.2.20')  # Offline fixture only
import panel,manager
with tempfile.TemporaryDirectory() as td:
    dest=Path(td)
    with patch.object(panel,'ROOT',dest),patch.object(panel,'RUN',dest),patch.object(panel,'NOAUTO',dest/'autostart.off'),patch.object(manager,'DISABLED',dest/'disabled'):
        assert panel.status()['auto'] and panel.status()['autoCapable']
        assert not panel.action('autoOff')['auto']
        assert not panel.action('autoOff')['auto']
        assert panel.NOAUTO.exists()
        with patch.object(panel.subprocess,'run') as start,patch.object(panel.time,'sleep'):
            panel.gate.acquire()
            panel.task('start')
            assert start.call_args.args[0][-1]=='manual'
        assert not panel.status()['auto']
        with patch.object(panel,'status',return_value={'phase':'streaming'}),patch.object(panel,'action') as a:
            panel.PanelServer.service_actions(None)
            a.assert_not_called()
        with patch.object(panel,'status',return_value={'phase':'standby'}),patch.object(panel,'action') as a:
            panel.PanelServer.service_actions(None)
            a.assert_called_once_with('stop')
        assert panel.action('autoOn')['auto']
        assert not panel.NOAUTO.exists()
        manager.DISABLED.touch()
        assert not panel.status()['auto']
        assert panel.action('autoOn')['auto']
print('autostart: default, idempotent on/off, manual start, active stream, standby, restore OK')