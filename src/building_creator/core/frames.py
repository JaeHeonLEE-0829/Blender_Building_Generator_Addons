"""Rigid village frames. The environment owns them; references never imply identity."""
from copy import deepcopy
import math
from building_creator.core.values import canonical_json


_SCALAR_TYPES = (int, str, bool, type(None))


def _fast_json_ok(frame):
    if type(frame) is not dict:
        return False
    for k, v in frame.items():
        if type(k) is not str:
            return False
        t = type(v)
        if t is float:
            if not math.isfinite(v):
                return False
        elif t in _SCALAR_TYPES:
            continue
        elif k == 'origin' and t in (list, tuple):
            for x in v:
                xt = type(x)
                if xt is float:
                    if not math.isfinite(x):
                        return False
                elif xt is not int:
                    return False
        elif t is dict and not v:
            continue
        else:
            return False
    return True


def validate(frame):
    if not _fast_json_ok(frame):
        canonical_json(frame)
    origin = frame.get('origin', ())
    yaw = frame.get('yaw')
    if len(origin) != 3 or type(yaw) not in (int, float):
        raise ValueError('좌표계의 위치와 수평 회전이 필요합니다.')
    if frame.get('scale', 1) != 1 or frame.get('pitch', 0) != 0 or frame.get('roll', 0) != 0:
        raise ValueError('마을은 이동과 Z축 회전만 지원합니다. 배율은 1입니다.')
    if type(origin) in (list, tuple):
        if not (type(origin[0]) in (int, float) and math.isfinite(origin[0]) and
                type(origin[1]) in (int, float) and math.isfinite(origin[1]) and
                type(origin[2]) in (int, float) and math.isfinite(origin[2]) and
                math.isfinite(yaw)):
            raise ValueError('Invalid village frame')
    elif not all(type(v) in (int, float) and math.isfinite(v) for v in (*origin, yaw)):
        raise ValueError('Invalid village frame')
    return frame


def resolve(frames, frame_id):
    if frames is None or frame_id not in frames:
        raise ValueError('필수 마을 좌표계가 없습니다: ' + str(frame_id))
    return validate(frames[frame_id])


def point(frame, p, inverse=False):
    validate(frame)
    x, y = p[:2]
    z = p[2] if len(p) > 2 else 0
    ox, oy, oz = frame['origin']
    c, s = math.cos(frame['yaw']), math.sin(frame['yaw'])
    if inverse:
        x, y, z = x - ox, y - oy, z - oz
        result = [c*x+s*y, -s*x+c*y, z]
    else:
        result = [ox+c*x-s*y, oy+s*x+c*y, oz+z]
    return result if len(p) > 2 else result[:2]


def forward_projection(frame):
    """Snapshot a validated rigid frame for a batch of local coordinates."""
    validate(frame)
    ox,oy,oz=frame['origin']
    c,s=math.cos(frame['yaw']),math.sin(frame['yaw'])
    def project(p):
        x,y=p[:2]
        xy=[ox+c*x-s*y,oy+s*x+c*y]
        if len(p)>2:xy.append(oz+p[2])
        return xy
    return project


def inverse_projection(frame):
    """Snapshot a validated rigid frame for a batch of world coordinates."""
    validate(frame)
    ox,oy,oz=frame['origin']
    c,s=math.cos(frame['yaw']),math.sin(frame['yaw'])
    def project(p):
        x,y=p[:2]
        x-=ox;y-=oy
        xy=[c*x+s*y,-s*x+c*y]
        if len(p)>2:xy.append(p[2]-oz)
        return xy
    return project


def edited_point(frame,local,shown,current):
    """Apply only changed world display axes, preserving authored doubles."""
    world=point(frame,local);dx,dy=(0. if current[i]==shown[i] else current[i]-world[i] for i in (0,1));c,s=math.cos(frame['yaw']),math.sin(frame['yaw'])
    return [local[0]+c*dx+s*dy,local[1]-s*dx+c*dy,local[2] if current[2]==shown[2] else current[2]-frame['origin'][2]]


def placement_in_world(p, frames=None):
    result = deepcopy(p)
    if p.get('frame_id'):
        frame = resolve(frames, p['frame_id'])
        if p.get('owner_id')!=frame.get('owner_id'):
            raise ValueError('배치 소유자와 마을 좌표계가 일치하지 않습니다: '+p.get('placement_id',''))
        result['position'] = point(frame, p['position'])
        result['yaw'] = p['yaw'] + frame['yaw']
    return result


def placement_in_local(p, frame):
    result = deepcopy(p)
    result['position'] = point(frame, p['position'], inverse=True)
    result['yaw'] = p['yaw'] - frame['yaw']
    return result
