"""Native fixture preparation only; no UI acceptance claims."""
from building_creator.blender.adapters.environment import load_environment,load_environment_plan
from building_creator.blender.adapters.city import load_city
from building_creator.blender.fence_runtime import proposal
from building_creator.blender.ground_sources import surface
from building_creator.core.parcels import root
from building_creator.core.frames import point
from building_creator.application.commands.shared_fences import propose as shared

def add_fences(scene,ids,publish,independent=True):
    s=scene.bc_environment;s.fence_shared=False
    if independent:
        for i,pid in enumerate(ids):
            s.fence_parcel_id=pid;s.fence_action='CREATE';s.fence_scope='ALL';s.fence_omitted=True;s.fence_gate='NONE';s.fence_kit='CONCRETE';s.fence_material='LIGHT';s.fence_height=1.2;s.fence_inset=.3;s.fence_mode='FOLLOW'
            q=proposal(scene);assert not q['blocked'],q['report'];publish(q)
            s.fence_action='EDIT';s.fence_scope='EDGE';s.fence_omitted=False
            e=load_environment(scene);s.fence_site_id=next(k for k,v in e.data['sites'].items() if v.get('parcel_id')==pid)
            for edge in ([0,2,3] if i==0 else [0,2] if i==1 else [0,1,2]):
                s.fence_edge=edge;s.fence_gate='SWING' if edge==0 else 'KEEP';s.fence_gate_width=3;s.fence_gate_position=.5;s.fence_opened=True
                q=proposal(scene);assert not q['blocked'],q['report'];publish(q)
    for i in (0,1):
        e=load_environment(scene);p=e.data['parcels'][ids[i]];f=e.data['frames'][p['frame_id']];sampler=surface(scene,e,root(e.data,p['ground_id']),plan=load_environment_plan(scene))[0]
        def sample(q):return sampler(*point(f,q)[:2])-f['origin'][2]
        q=shared(e,load_city(scene),ids[i],1,ids[i+1],3,'CREATE',sample=sample);assert not q['blocked'],q['report'];publish(q)
