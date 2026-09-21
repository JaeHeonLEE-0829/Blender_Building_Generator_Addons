"""Produce a reproducible installable legacy add-on ZIP from runtime sources."""
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def package(destination=None):
    destination=Path(destination or ROOT/'dist/building_creator-0.7.0.zip')
    destination.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED) as archive:
        for path in sorted((ROOT/'src/building_creator').rglob('*')):
            if path.is_file() and path.suffix in ('.py','.json') and '__pycache__' not in path.parts:
                info=zipfile.ZipInfo(path.relative_to(ROOT/'src').as_posix(),date_time=(2026,9,21,0,0,0))
                info.compress_type=zipfile.ZIP_DEFLATED
                archive.writestr(info,path.read_bytes())
    return destination


if __name__=='__main__':
    print(package())
