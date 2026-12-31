"""Apply the repository's same-length metadata cleanup to just the chandler outputs."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT/'Scripts'))
from scrub_private_paths import Rules, binary_views, binary_fix


def clean(path):
    data = path.read_bytes()
    rules = Rules()
    views = list(binary_views(path, data))
    if not views:
        raise RuntimeError(f'Cannot read {path.name}. Use Python with zstd support.')
    for raw in views:
        # The importer prefixes its absolute filename with Factory_.
        # Treat it as a path boundary just for the metadata scan.
        rules.harvest(raw.replace(b"Factory_/", b"Factory /"))
    portable = binary_fix(data, rules)
    if path.suffix == '.uasset' and len(portable) != len(data):
        raise ValueError('Package offsets must be preserved')
    if any(rules.findings(raw) for raw in binary_views(path, portable)):
        raise ValueError(f'Private paths remain in {path.name}')
    if portable != data:
        temp = path.with_suffix(path.suffix + '.tmp')
        temp.write_bytes(portable)
        temp.replace(path)


if __name__ == '__main__':
    clean(HERE/'Chandler.blend')
    for suffix in ('BC', 'N', 'ORM'):
        clean(ROOT/f'Content/Dink/Textures/Chandler/T_Chandler_Tallow_{suffix}.uasset')
