"""Validate the distribution and inspect a simulated TV installation, offline."""
import importlib.util
import io
import json
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / 'runtime'))
import endpoints

spec = importlib.util.spec_from_file_location('setup_tv', BASE / 'install/setup.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class Packaging(unittest.TestCase):
    def test_endpoints(self):
        for addr in ('0.0.0.0', '127.0.0.1', '8.8.8.8', '10.23.0.5',
                     'example.com', '::1', '10.23.0.7:80'):
            with self.assertRaises(ValueError):
                endpoints.validate('10.23.0.5', addr)

    def test_manifest(self):
        setup.verify_files()
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            for name in ('app', 'runtime', 'service', 'install'):
                shutil.copytree(BASE/name, out/name)
            for name in ('SHA256SUMS', 'install.sh'):
                shutil.copyfile(BASE/name, out/name)
            with patch.object(setup, 'BASE', out):
                (out/'service/unexpected.js').touch()
                with self.assertRaises(ValueError):
                    setup.verify_files()
                (out/'service/unexpected.js').unlink()
                (out/'runtime/start.sh').write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    setup.verify_files()

    def test_first_boot_does_not_start_before_pairing(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            shutil.copytree(BASE/'runtime', base/'runtime')
            init = base/'init'
            init.mkdir()
            root = base/'live'
            with patch.multiple(setup, BASE=base, ROOT=root, INIT=init), \
                    patch.object(setup, 'run') as command, patch.object(setup, 'restart_panel') as panel, \
                    patch.object(Path, 'symlink_to'):
                setup.activate(None)
                self.assertEqual(endpoints.read_pair(root/'devices.json'), (None, None))
                panel.assert_called_once()
                command.assert_not_called()

    def test_per_device_build(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            for name in ('app', 'runtime', 'service'):
                shutil.copytree(BASE/name, base/name)
            root = base/'live'
            init = base/'init'
            init.mkdir()
            pair = endpoints.validate('10.23.0.5', '10.23.0.6')
            with patch.multiple(setup, BASE=base, ROOT=root, INIT=init), \
                    patch.object(setup, 'run'), patch.object(setup, 'restart_panel'), \
                    patch.object(Path, 'symlink_to') as hook:
                setup.activate(pair)
                self.assertEqual(hook.call_count, 2)
                self.assertEqual(endpoints.read_pair(root/'devices.json'), pair)
                self.assertTrue((root/'vk-rtp-tcp.enabled').is_file())
                self.assertTrue((root/'rtp-qos.enabled').is_file())
                setup.pack()
                data = (base/'zeppelin-pro.ipk').read_bytes()
                self.assertEqual(data[:8], b'!<arch>\n')
                pos = 8
                parts = {}
                while pos < len(data):
                    header = data[pos:pos+60]
                    size = int(header[48:58])
                    pos += 60
                    parts[header[:16].strip()] = data[pos:pos+size]
                    pos += size + size % 2
                with tarfile.open(fileobj=io.BytesIO(parts[b'data.tar.gz']), mode='r:gz') as payload:
                    target = 'usr/palm/services/' + setup.JS + '/panel-token.json'
                    self.assertEqual(payload.extractfile(target).read(), (root/'panel-token.json').read_bytes())
                    self.assertFalse(any('devices.json' in n for n in payload.getnames()))
                    self.assertIn('usr/palm/applications/' + setup.ID + '/index.html', payload.getnames())


if __name__ == '__main__':
    unittest.main()
