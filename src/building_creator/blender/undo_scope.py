"""Bounded transaction scope journal. Contains values and IDs, never Blender IDs.

The scene cursor participates in Blender's undo snapshot. Missing history or an
unchanged cursor is an unknown external operation and requires normal recovery.
This cursor is not document identity and does not affect deterministic plans.
"""
from collections import OrderedDict
from uuid import uuid4
import json

_records=OrderedDict()
SCENE='bc_undo_scene'
CURSOR='bc_undo_cursor'


def scene_key(scene):
    if scene.get(SCENE):return scene[SCENE]
    for field,key in (('bc_environment_document','environment_id'),('bc_city_document','city_id')):
        if scene.get(field):return json.loads(scene[field])[key]
    return scene.get('bc_city_design_id')


def clear():
    _records.clear()


def record(scene, changes):
    if not changes.changes:return
    if not scene.get(SCENE):scene[SCENE]=scene_key(scene) or str(uuid4())
    before=scene.get(CURSOR,'')
    token=str(uuid4())
    scopes={}
    for c in changes.changes:
        kind=(c.after or c.before).payload['geometry'].get('kind','BUILDING')
        family='CITY' if kind.startswith('CITY_') else 'ENVIRONMENT' if kind.startswith('ENV_') else 'BUILDING'
        scopes.setdefault(family,set()).add(c.component_id)
    _records[token]=(before,changes.building_id,scopes)
    while len(_records)>256:_records.popitem(last=False)
    scene[CURSOR]=token


def between(before, after):
    if before==after:return None
    # One native step can contain several nested transactions in either direction.
    for start,end in ((before,after),(after,before)):
        result=[];visited=set()
        while start!=end and start in _records and start not in visited:
            visited.add(start)
            parent,owner,scope=_records[start]
            result.append((owner,scope));start=parent
        if start==end:return result
    return None
