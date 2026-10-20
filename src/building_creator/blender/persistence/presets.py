"""User-library JSON presets. No executable content and no implicit overwrite."""
import json
import hashlib
import os
from pathlib import Path
import tempfile
import uuid
import bpy
from building_creator.application.commands.designs import validate_preset
from building_creator.core.values import canonical_json


def directory():
    return Path(bpy.utils.user_resource('CONFIG',path='building_creator/presets',create=True))


def read(path):
    path=Path(path)
    if path.stat().st_size>32*1024*1024:
        raise ValueError('Preset exceeds 32 MiB')
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:
                raise ValueError('Duplicate preset JSON key')
            result[key]=value
        return result
    document=json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=unique)
    validate_preset(document)
    return document


def save(document,root=None):
    validate_preset(document)
    content=canonical_json(document)
    if len(content.encode('utf-8'))>32*1024*1024:
        raise ValueError('Preset exceeds 32 MiB; use an editable .blend backup for this design')
    root=Path(root) if root is not None else directory()
    root.mkdir(parents=True,exist_ok=True)
    path=root/(str(uuid.uuid4())+'.json')
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=root,suffix='.tmp',delete=False) as stream:
            temporary=Path(stream.name)
            stream.write(content)
            stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary,path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    return path


_enum_strings={}
_metadata={}


def items(self,context):
    result=[('NONE','전체 프리셋 선택 / Choose whole preset','',0)]
    numbers={0}
    for path in sorted(directory().glob('*.json')):
        try:
            stat=path.stat()
            stamp=(stat.st_mtime_ns,stat.st_size)
            cached=_metadata.get(str(path))
            if cached is None or cached[0]!=stamp:
                document=read(path)
                cached=(stamp,document['name'],document['blueprint']['parameters'].get('building.type',''))
                _metadata[str(path)]=cached
            # Dynamic EnumProperty stores an integer. A directory insertion must
            # not silently change an existing selection to a different preset.
            number=int.from_bytes(hashlib.sha256(path.name.encode()).digest()[:4],'big')&0x7fffffff
            if number in numbers:
                continue
            numbers.add(number)
        except (ValueError,OSError,KeyError,TypeError):
            continue
        item=(path.name,cached[1],cached[2],number)
        _enum_strings[item]=item
        result.append(_enum_strings[item])
    return result


def selected_path(settings):
    name=settings.building_preset
    if name=='NONE' or Path(name).name!=name or not name.endswith('.json'):
        raise ValueError('Choose a whole-building preset / 전체 프리셋을 선택하세요')
    return directory()/name
