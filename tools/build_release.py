"""Build the portable TV payload and verify every archived byte against SHA256SUMS."""
import gzip
import hashlib
import io
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist'
ARCHIVE = 'Zeppelin-PRO-2.3.1.tar.gz'


def contents():
    manifest = (ROOT / 'SHA256SUMS').read_bytes()
    bundle = {'SHA256SUMS': manifest}
    for line in manifest.decode('ascii').splitlines():
        digest, name = line.split('  ', 1)
        path = ROOT / name
        if (name in bundle or path.is_symlink() or
                not path.resolve().is_relative_to(ROOT) or
                path.relative_to(ROOT).as_posix() != name or
                (name not in ('install.sh', 'install/setup.py') and
                 not name.startswith(('runtime/', 'app/', 'service/')))):
            raise ValueError(name)
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError('Checksum mismatch for ' + name)
        bundle[name] = data
    return bundle


def build():
    files = contents()
    OUT.mkdir(exist_ok=True)
    target = OUT / ARCHIVE
    with target.open('wb') as raw, gzip.GzipFile(
            filename='', mode='wb', fileobj=raw, mtime=0, compresslevel=9) as gz:
        with tarfile.open(fileobj=gz, mode='w|', format=tarfile.USTAR_FORMAT) as tar:
            for name, data in sorted(files.items()):
                entry = tarfile.TarInfo(name)
                entry.mode = 0o755 if name.endswith('.sh') else 0o644
                entry.size = len(data)
                tar.addfile(entry, io.BytesIO(data))
    with tarfile.open(target, 'r:gz') as tar:
        if tar.getnames() != sorted(files):
            raise ValueError('Unexpected archive contents')
        for item in tar:
            if not item.isfile() or tar.extractfile(item).read() != files[item.name]:
                raise ValueError(item.name)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (OUT / (ARCHIVE + '.sha256')).write_bytes((digest + '  ' + ARCHIVE + '\n').encode())
    print(ARCHIVE, len(files), 'files', digest)


if __name__ == '__main__':
    build()
