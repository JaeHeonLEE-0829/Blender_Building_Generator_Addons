"""Value-only edge conversion for actual environment blockout previews."""
from array import array
from building_creator.core.frames import point,forward_projection
import math

def _indexed_lines(g):
    """Compile the existing ordered edge stream; transform each referenced vertex once."""
    kind=g['kind']
    if kind in ('ENV_EXTERNAL','ENV_GROUND_LINK'):
        x0,y0,x1,y1=g['bounds']
        vertices=[(x0,y0,.03),(x1,y0,.03),(x1,y1,.03),(x0,y1,.03)]
        faces=[range(4)]
    elif kind=='ENV_CURVE':
        vertices=g['points']
        faces=None
    elif kind=='ENV_LIGHT':
        x,y,z=g['position'];h=g['size']/2;c,s=math.cos(g['yaw']),math.sin(g['yaw'])
        vertices=[[x+c*u-s*v,y+s*u+c*v,z] for u,v in ((-h,-h),(h,-h),(h,h),(-h,h))]
        faces=[range(4)]
    elif 'faces' in g and 'vertices' in g:
        vertices=g['vertices'];faces=g['faces']
    else:raise ValueError('미리보기에서 지원하지 않는 실제 환경 형상입니다: '+kind)
    pairs=(zip(range(len(vertices)-1),range(1,len(vertices))) if faces is None else
           ((face[i],face[(i+1)%len(face)]) for face in faces for i in range(len(face))))
    positions=[];order=array('I');seen={}
    transform=None
    for i,j in pairs:
        for index in (i,j):
            slot=seen.get(index)
            if slot is None:
                p=vertices[index]
                if 'frame' in g:
                    if transform is None:transform=forward_projection(g['frame'])
                    p=transform(p)
                slot=len(positions)
                positions.append(p)
                seen[index]=slot
            order.append(slot)
    return positions,order


def lines(g):
    positions,order=_indexed_lines(g)
    if 'frame' in g:return [list(positions[i]) for i in order]
    return [positions[i] for i in order]


def component_lines(component):
    """Keep a compact immutable drawing with its exact immutable planned component."""
    drawing=getattr(component,'_preview_lines',None)
    if drawing is None:
        positions,order=_indexed_lines(component.payload['geometry'])
        drawing=(tuple(tuple(p) for p in positions),order.tobytes())
        object.__setattr__(component,'_preview_lines',drawing)
    positions,encoded=drawing
    return (positions[i] for i in memoryview(encoded).cast('I'))


def building_box_lines(placement,shape,frame=None,*,project=None):
    """Twelve ordered outline edges in the same world frame as the placement instance."""
    from building_creator.core.city import corners
    lower=corners(placement,shape)
    upper=[(x,y,z+shape['height']) for x,y,z in lower]
    if project is not None:
        lower=[project(p) for p in lower]
        upper=[project(p) for p in upper]
    elif frame is not None:
        proj=forward_projection(frame)
        lower=[proj(p) for p in lower]
        upper=[proj(p) for p in upper]
    edges=zip(lower,lower[1:]+lower[:1])
    top=zip(upper,upper[1:]+upper[:1])
    return [p for pair in (*edges,*top,*zip(lower,upper)) for p in pair]


def building_box_triangles(placement,shape,frame=None,*,project=None):
    """Twelve solid triangles forming a closed 3D building mass for shaded blockout preview."""
    from building_creator.core.city import corners
    lower=corners(placement,shape)
    upper=[(x,y,z+shape['height']) for x,y,z in lower]
    if project is not None:
        lower=[project(p) for p in lower]
        upper=[project(p) for p in upper]
    elif frame is not None:
        proj=forward_projection(frame)
        lower=[proj(p) for p in lower]
        upper=[proj(p) for p in upper]
    if len(lower)<3:
        return []
    tris=[]
    # Top and bottom caps (fan)
    for k in range(1,len(lower)-1):
        tris.extend((upper[0],upper[k],upper[k+1]))
        tris.extend((lower[0],lower[k+1],lower[k]))
    # Side walls
    n=len(lower)
    for i in range(n):
        j=(i+1)%n
        tris.extend((lower[i],lower[j],upper[j],lower[i],upper[j],upper[i]))
    return tris


def component_triangles(component):
    """Convert a planned environment component's faces into world-space triangle vertices."""
    g=component.payload['geometry']
    if 'faces' not in g or 'vertices' not in g:
        return []
    vertices=g['vertices']
    if 'frame' in g:
        proj=forward_projection(g['frame'])
        vertices=[proj(p) for p in vertices]
    tris=[]
    for face in g['faces']:
        if len(face)<3:
            continue
        p0=vertices[face[0]]
        for k in range(1,len(face)-1):
            tris.extend((p0,vertices[face[k]],vertices[face[k+1]]))
    return tris


def classify_preview_layer(semantic: str) -> str:
    """Group environment component semantics into distinct visual preview layers."""
    if semantic.startswith(('terrain:','mesh:','external:','link:')):
        return 'TERRAIN'
    if semantic.startswith(('water','coast:')):
        return 'WATER'
    if semantic.startswith(('road:','junction:','crossing:','bridge:')):
        return 'ROAD'
    if semantic.startswith('cultivation:'):
        return 'CULTIVATION'
    if semantic.startswith(('parcel:','yard:','site:','region:')):
        return 'PARCEL'
    if semantic.startswith('scatter:'):
        return 'VEGETATION'
    return 'DETAIL'


def import_building_outlines(preset,origin,yaw):
    """Source-ID projection of a checked transport. Terrain and whole-scene validation follow."""
    from building_creator.core import environment
    from building_creator.core.city import CityDocument,footprint
    from building_creator.core.blueprint.model import BuildingBlueprint
    from building_creator.core.frames import resolve,validate
    from building_creator.core.values import validate_id
    from building_creator.application.commands.village import FORMAT
    if preset.get('format')!=FORMAT or preset.get('version') not in ('1.0.0','1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0'):
        return {}
    payload=preset['payload']
    env=payload['environment']
    if env.get('format')!=environment.FORMAT or env.get('version') not in environment.SUPPORTED_VERSIONS:
        return {}
    villages=env.get('villages',{})
    if len(villages)!=1:return {}
    vid,village=next(iter(villages.items()))
    if village.get('ground_mode','SELF')!='SELF' or village.get('resource_version',1) not in (1,2,3,4,5,6):
        return {}
    validate_id(vid,'vlg')
    fid=village['frame_id']
    validate_id(fid,'frame')
    if any(g.get('kind') not in ('TERRAIN','MESH') or g.get('owner_id')!=vid
           for g in env.get('grounds',{}).values()):
        return {}
    source_frame=resolve(env['frames'],fid)
    if source_frame.get('owner_id')!=vid:return {}
    frame=validate(dict(source_frame,origin=list(origin),yaw=yaw))
    project=forward_projection(frame)
    city=CityDocument(payload['city'])
    if city.read_only:return {}
    shapes={}
    outlines={}
    for pid,placement in city.data['placements'].items():
        if (placement.get('owner_id'),placement.get('frame_id'),placement.get('environment_id'))!=(vid,fid,env['environment_id']):
            return {}
        did=placement['design_id']
        if did not in shapes:
            blueprint=BuildingBlueprint(payload['blueprints'][did])
            if blueprint.read_only or blueprint.building_id!=did:return {}
            shape=footprint(blueprint.parameters)
            if not all(math.isfinite(shape[k]) and shape[k]>0 for k in ('width','depth','height')):
                return {}
            shapes[did]=shape
        outlines[pid]=building_box_lines(placement,shapes[did],project=project)
    return outlines
