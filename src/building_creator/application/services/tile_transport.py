"""Bounded immutable tile bundles, independent of authority, paths and Blender.

ManagedCache verifies every outer file byte on each planning session. Directory
validation and original per-member canonical/hash/identity checks are separate.
"""
import json
import struct
from building_creator.core.values import canonical_json

PREFIX='environment-tile-pack-v1:'
MAGIC=b'BC-TILE-PACK\x01\n'
MAX_ITEMS=256
MAX_HEADER=128*1024


def pack(items):
    """Return a deterministic key and bytes for unique (token, bytes) pairs."""
    items=sorted(items);keys=[key for key,_ in items]
    if not items or len(items)>MAX_ITEMS or len(set(keys))!=len(items):
        raise ValueError('Invalid tile bundle members')
    offset=0;directory=[];payload=[]
    for key,data in items:
        if not isinstance(key,str) or not isinstance(data,bytes):raise ValueError('Invalid tile transport')
        directory.append([key,offset,len(data)]);payload.append(data);offset+=len(data)
    header=canonical_json(directory).encode('utf8')
    if len(header)>MAX_HEADER:raise ValueError('Tile bundle directory too large')
    return PREFIX+canonical_json(keys),MAGIC+struct.pack('>I',len(header))+header+b''.join(payload)


def members(key):
    if not isinstance(key,str):raise ValueError('Invalid tile bundle key')
    if not key.startswith(PREFIX):return ()
    keys=json.loads(key[len(PREFIX):])
    if (not isinstance(keys,list) or not keys or len(keys)>MAX_ITEMS or
            any(not isinstance(k,str) for k in keys) or keys!=sorted(set(keys))):
        raise ValueError('Invalid tile bundle key')
    return tuple(keys)


def unpack(key,data):
    """Verify complete directory coverage; return immutable member byte views."""
    keys=members(key);start=len(MAGIC)+4
    if not keys or data[:len(MAGIC)]!=MAGIC or len(data)<start:raise ValueError('Invalid tile bundle')
    size=struct.unpack('>I',data[len(MAGIC):start])[0]
    if size>MAX_HEADER or start+size>len(data):raise ValueError('Invalid tile bundle directory size')
    directory=json.loads(data[start:start+size]);start+=size
    if not isinstance(directory,list) or len(directory)!=len(keys):raise ValueError('Invalid tile directory')
    offset=0;result={};view=memoryview(data)
    for expected,row in zip(keys,directory):
        if (not isinstance(row,list) or len(row)!=3 or row[0]!=expected or
                type(row[1]) is not int or type(row[2]) is not int or row[1]!=offset or row[2]<0 or
                start+offset+row[2]>len(data)):
            raise ValueError('Invalid tile member span')
        result[expected]=view[start+offset:start+offset+row[2]];offset+=row[2]
    if start+offset!=len(data):raise ValueError('Trailing tile bundle bytes')
    return result
