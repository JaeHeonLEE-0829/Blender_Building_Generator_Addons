"""Pure geometry projection of a copied facility Asset into its local frame.

The source record stays immutable. The host must validate its identity and
resource dependencies before publication; this function never touches bpy.
"""
from copy import deepcopy
from building_creator.core.semantic.spatial import transform_point,transform_normal
from building_creator.core.values import Transform,digest
from building_creator.validation.plans import validate_geometry


def body(record,position,yaw):
    import math
    if not isinstance(record,dict) or digest(record.get('asset'))!=record.get('document_sha256') or digest(record.get('realization'))!=record.get('realization_sha256'):
        raise ValueError('생활시설 복사 자원의 실제 내용 해시가 다릅니다.')
    asset=record['asset'];source=record['realization']
    if source.get('kind')!='MESH':raise ValueError('생활시설 복사 자산은 메시가 필요합니다.')
    validate_geometry(source)
    if len(position)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in (*position,yaw)):
        raise ValueError('생활시설 위치·회전은 유한해야 합니다.')
    adapter=asset.get('adapter_transform') or Transform(space='ASSET').to_dict()
    Transform.from_dict(adapter)
    frame=Transform(tuple(position),(math.cos(yaw/2),0,0,math.sin(yaw/2)),space='LOCAL').to_dict()
    result=deepcopy(source)
    result['vertices']=[transform_point(transform_point(p,adapter),frame) for p in source['vertices']]
    if 'corner_normals' in source:
        result['corner_normals']=[[transform_normal(transform_normal(n,adapter),frame) for n in face] for face in source['corner_normals']]
    # Negative determinant reverses winding. Preserve every face-corner value
    # alongside its vertex; POINT/EDGE/FACE attributes retain their indices.
    if math.prod(adapter['scale'])<0:
        result['faces']=[list(reversed(face)) for face in source['faces']]
        for key in ('corner_uvs','corner_normals'):
            if key in result:result[key]=[list(reversed(face)) for face in result[key]]
        if 'uv_maps' in result:result['uv_maps']={key:[list(reversed(face)) for face in faces] for key,faces in result['uv_maps'].items()}
        for item in result.get('attributes',[]):
            if item.get('domain')=='CORNER':
                values=item['values'];offset=0;out=[]
                for face in source['faces']:
                    n=len(face);out.extend(reversed(values[offset:offset+n]));offset+=n
                item['values']=out
    validate_geometry(result)
    result['kind']='ENV_MESH'
    result['facility_asset_binding']={'asset_id':asset['asset_id'],'asset_version':asset['version'],
                                      'content_hash':asset['content_hash'],'binding_mode':'EXACT'}
    return result
