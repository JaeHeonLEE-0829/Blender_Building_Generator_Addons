"""Optional, derived self-ground viewport geometry. No object, ID or scene authority."""
from base64 import b64decode, b64encode
from collections import Counter
from dataclasses import dataclass
import hashlib
import math
import zlib

from building_creator.core.values import digest

from building_creator.application.commands.village_blockout import KEY,VERSION,RECIPE,known

MAX_BYTES=48*1024*1024
MAX_POINTS=4_000_000
MAX_PACKED=24*1024*1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def raw_hash(raw):
    return sha(raw.encode('utf8')) if raw is not None else None


def _eligible(data):
    villages=data.get('villages',{})
    if len(villages)!=1 or any(data.get(k) for k in ('connections','coasts','bridges','water_nodes','water_edges')):
        return None
    vid,v=next(iter(villages.items()))
    frame=data['frames'].get(v['frame_id'])
    if not frame or frame.get('owner_id')!=vid or v.get('ground_mode','SELF')!='SELF':
        return None
    if not data.get('grounds') or any(g['kind']!='TERRAIN' or g.get('applications') or g.get('application_target')
             or g.get('frame_id')!=v['frame_id'] for g in data['grounds'].values()):
        return None
    if any(r.get('kind')!='RESIDENTIAL' for r in data['regions'].values()):
        return None
    return {'origin':frame['origin'],'yaw':frame['yaw']}


def _packed_layer(document,pose,cancelled):
    """Encode all rendered edge occurrences, retaining duplicate and shared mesh edges."""
    import numpy as np
    from building_creator.generators.environment import EnvironmentGenerator
    from building_creator.blender.environment_preview import lines
    if cancelled():return None
    plan=EnvironmentGenerator().generate(document,blockout=True)
    vertices=[];indices=[];count=0;points=0;categories=Counter()
    for component in plan.components:
        if cancelled():return None
        geometry=component.payload['geometry']
        if geometry.get('frame')!=pose:return None
        g=dict(geometry);del g['frame']
        if 'faces' in g and 'vertices' in g and g['kind'] not in ('ENV_EXTERNAL','ENV_GROUND_LINK','ENV_CURVE','ENV_LIGHT'):
            local=np.asarray(g['vertices'],dtype='<f8').reshape(-1,3)
            endpoints=[k for ring in g['faces'] for a,b in zip(ring,ring[1:]+ring[:1]) for k in (a,b)]
        else:
            local=np.asarray(lines(g),dtype='<f8').reshape(-1,3)
            endpoints=range(len(local))
        edge=np.asarray(endpoints,dtype='<u4')
        if len(edge) and int(edge.max())>=len(local):return None
        vertices.append(local);indices.append(edge+count)
        count+=len(local);points+=len(edge)
        if count*24+points*4>MAX_BYTES or points>MAX_POINTS:return None
        categories[component.component['semantic'].partition(':')[0]]+=1
    if not points:return None
    vertices=np.concatenate(vertices).astype('<f8',copy=False)
    indices=np.concatenate(indices).astype('<u4',copy=False)
    if not np.isfinite(vertices).all():return None
    raw=vertices.tobytes()+indices.tobytes()
    compressed=zlib.compress(raw,1)
    if len(compressed)>MAX_PACKED:return None
    return dict(vertex_count=count,endpoint_count=points,components=dict(categories),
                sha256=sha(raw),data=b64encode(compressed).decode('ascii'))


def _same_draw_input(source,captured):
    # Empty scene frames have no local components for the supported self-ground subset.
    # Require identical complete document values except for unused, unowned empty frames.
    left=dict(source);right=dict(captured)
    owner_frame=next(iter(captured['villages'].values()))['frame_id']
    extras=set(source['frames'])-{owner_frame}
    if extras:
        for records in source.values():
            if isinstance(records,dict) and any(isinstance(r,dict) and r.get('frame_id') in extras for r in records.values()):
                return False
        if any(s.get('frame_id') in extras for s in source.get('strokes',())):return False
        left['frames']={owner_frame:source['frames'][owner_frame]}
    return left==right


def attach(preset,source,raw_documents,cancelled):
    """Worker-only optional export. Unknown metadata and the canonical payload are retained."""
    from building_creator.core.environment import EnvironmentDocument
    payload=preset['payload']
    prior=preset.get(KEY)
    if prior is not None and not known(prior):return preset
    preset={k:v for k,v in preset.items() if k!=KEY}
    if preset['version'] not in ('1.0.0','1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0'):
        return preset
    try:
        data=payload['environment']
        pose=_eligible(data)
        if not pose or not payload['city']['placements'] or cancelled():return preset
        incoming=_packed_layer(EnvironmentDocument(data),pose,cancelled)
        if incoming is None:return preset
        destination=None
        if _eligible(source.data)==pose:
            if _same_draw_input(source.data,data):
                destination='incoming'
            else:
                # The saved export may omit fences, wires or other selected resources.
                # A destination witness is made from the actual original document.
                dest=_packed_layer(source,pose,cancelled)
                if dest is not None:
                    destination='incoming' if dest==incoming else dest
        if cancelled():return preset
        record=dict(version=VERSION,recipe=RECIPE,payload_sha256=preset['sha256'],source_pose=pose,
                    source_documents=[raw_hash(v) for v in raw_documents],incoming=incoming,destination=destination)
        record['sha256']=digest(record)
        return {**preset,KEY:record}
    except (KeyError,ValueError,TypeError,OverflowError):
        return preset


@dataclass(frozen=True)
class Layer:
    vertices:object
    indices:object

    def points_at(self,pose):
        import numpy as np
        c,s=math.cos(pose['yaw']),math.sin(pose['yaw'])
        ox,oy,oz=pose['origin'];x,y,z=self.vertices.T
        projected=np.empty(self.vertices.shape,dtype='<f4')
        projected[:,0]=ox+c*x-s*y;projected[:,1]=oy+s*x+c*y;projected[:,2]=oz+z
        return projected[self.indices]


def _unpack(record):
    import numpy as np
    count=record['vertex_count'];points=record['endpoint_count']
    if type(count) is not int or type(points) is not int or count<=0 or not 0<points<=MAX_POINTS or points%2:
        raise ValueError('Invalid cached line counts')
    size=count*24+points*4;text=record['data']
    if type(text) is not str or size>MAX_BYTES or len(text)>(MAX_PACKED+2)//3*4:
        raise ValueError('Oversize blockout')
    decoder=zlib.decompressobj()
    raw=decoder.decompress(b64decode(text,validate=True),size+1)
    if len(raw)!=size or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail or sha(raw)!=record['sha256']:
        raise ValueError('Invalid cached line payload')
    vertices=np.frombuffer(raw,dtype='<f8',count=count*3).reshape(-1,3)
    indices=np.frombuffer(raw,dtype='<u4',count=points,offset=count*24)
    if int(indices.max())>=count or not np.isfinite(vertices).all():raise ValueError('Invalid cached vertices')
    return Layer(vertices,indices)


def complete_points(preset,raw_documents,origin,yaw,outlines):
    """Candidate eligibility only. The ordinary completed batch is the equality witness."""
    r=preset.get(KEY)
    if not known(r) or not outlines:return None
    import numpy as np
    try:
        if r['payload_sha256']!=preset['sha256'] or r['source_pose']!=_eligible(preset['payload']['environment']):
            return None
        if digest({k:v for k,v in r.items() if k!='sha256'})!=r['sha256']:return None
        empty=all(v is None for v in raw_documents)
        if not empty and (r['destination'] is None or [raw_hash(v) for v in raw_documents]!=r['source_documents']):
            return None
        layer=_unpack(r['incoming'])
        pieces=[]
        if not empty:
            dest=layer if r['destination']=='incoming' else _unpack(r['destination'])
            pieces.append(dest.points_at(r['source_pose']))
        pieces.append(layer.points_at({'origin':origin,'yaw':yaw}))
        pieces.append(np.asarray([v for box in outlines.values() for v in box],dtype='<f4'))
        if sum(map(len,pieces))>2*MAX_POINTS+len(outlines)*24:return None
        result=np.concatenate(pieces)
        if not np.isfinite(result).all():return None
        result.setflags(write=False)
        return result
    except (ValueError,KeyError,IndexError,TypeError,OverflowError,zlib.error):
        return None


def segment_signature(points):
    """Hash exactly the unordered, undirected multiset of native float32 LINES segments."""
    import numpy as np
    coords=np.asarray(points,dtype='<f4').reshape(-1,2,3).copy()
    coords[coords==0]=0  # +0 and -0 draw identically.
    pairs=coords.view('<u4')
    a,b=pairs[:,0],pairs[:,1]
    flip=(a[:,0]>b[:,0])|((a[:,0]==b[:,0])&((a[:,1]>b[:,1])|((a[:,1]==b[:,1])&(a[:,2]>b[:,2]))))
    pairs[flip]=pairs[flip,::-1]
    rows=pairs.reshape(-1,6).view('V24').reshape(-1)
    rows.sort()
    return sha(rows.tobytes())

