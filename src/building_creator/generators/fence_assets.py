"""Realize an exact copied panel in a selected boundary component's frame."""
import math
from building_creator.generators.facility_assets import body


def panel(record,part,samples,fence_id,slope_mode=None):
    a,b=part['a'],part['b'];yaw=math.atan2(b[1]-a[1],b[0]-a[0])
    if part['role'] in ('SWING','SLIDE'):
        from building_creator.core.gate_asset_motion import KEY,pose_vertex
        value=body(record,[0,0,0],0);groups=record['asset']['extensions'][KEY]['groups'];length=part['length']
        u=[(b[i]-a[i])/length for i in (0,1)];n=part['inward'];sign=1 if -u[1]*n[0]+u[0]*n[1]>0 else -1
        opened=part['gate']['opened'];c,s=math.cos(yaw),math.sin(yaw);base=part['gate']['level']
        moved=[pose_vertex(v,g,length,part['role'],sign,opened) for v,g in zip(value['vertices'],groups)]
        value['vertices']=[[a[0]+c*x-s*y,a[1]+s*x+c*y,base+z] for x,y,z in moved]
        if 'corner_normals' in value:
            rotated=[]
            for face,normals in zip(value['faces'],value['corner_normals']):
                group=groups[face[0]];angle=(sign if group=='LEFT' else -sign)*math.pi/2 if opened and part['role']=='SWING' else 0
                angle+=yaw;C,S=math.cos(angle),math.sin(angle);rotated.append([[C*x-S*y,S*x+C*y,z] for x,y,z in normals])
            value['corner_normals']=rotated
        binding=value.pop('facility_asset_binding')
        value.update(boundary_asset_binding=binding,fence_id=fence_id,fence_part=part['part_id'],boundary_role=part['role'],support_samples=samples)
        return value
    if not slope_mode:
        value=body(record,[a[0],a[1],samples[0]],yaw)
        binding=value.pop('facility_asset_binding')
        value.update(boundary_asset_binding=binding,fence_id=fence_id,fence_part=part['part_id'],boundary_role=part['role'],support_samples=samples)
        return value
    # Match the ordinary kit's explicit FOLLOW shear or STEP elevation while
    # retaining mesh topology, UVs, attributes and immutable source bytes.
    value=body(record,[0,0,0],0);c,s=math.cos(yaw),math.sin(yaw)
    base=max(samples) if slope_mode=='STEP' else samples[0]
    slope=(samples[2]-samples[0])/part['length'] if slope_mode=='FOLLOW' else 0.
    value['vertices']=[[a[0]+c*x-s*y,a[1]+s*x+c*y,base+z+slope*x] for x,y,z in value['vertices']]
    if 'corner_normals' in value:
        def normal(v):
            x,y,z=v
            if not any(v):return [0,0,0]
            x-=slope*z;length=math.sqrt(x*x+y*y+z*z);x,y,z=x/length,y/length,z/length
            return [c*x-s*y,s*x+c*y,z]
        value['corner_normals']=[[normal(n) for n in face] for face in value['corner_normals']]
    binding=value.pop('facility_asset_binding')
    value.update(boundary_asset_binding=binding,fence_id=fence_id,fence_part=part['part_id'],boundary_role=part['role'],support_samples=samples)
    return value


def clipped_panel(record,part,samples,fence_id,slope_mode=None):
    """Realize a copied asset, then clip only actual boundary crossings."""
    from building_creator.generators.asset_clipping import clip_convex
    from building_creator.core.fence_seams import distance
    value=panel(record,part,samples,fence_id,slope_mode)
    metadata={k:value.pop(k) for k in ('boundary_asset_binding','fence_id','fence_part','boundary_role','support_samples')}
    value['kind']='MESH'
    for clip in part.get('boundary_clips',()):
        if any(distance(clip,vertex)<0 for vertex in value['vertices']):value=clip_convex(value,clip)
    value['kind']='ENV_MESH';value.update(metadata);return value
