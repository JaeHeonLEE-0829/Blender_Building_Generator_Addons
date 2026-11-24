"""Junction edits share the road adapter's observation/contact/atomic validation."""
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city
from building_creator.blender.road_runtime import consume
from building_creator.application.services.road_proposal import compute_junction

FIELDS=('junction_id','junction_kind','junction_road_a_id','junction_segment_a_id','junction_road_b_id','junction_segment_b_id','junction_point_b_id','junction_region_id','junction_height','junction_width_a','junction_walk_a','junction_width_b','junction_walk_b','junction_coedit_crossings')
def inputs(scene):return tuple(getattr(scene.bc_environment,k) for k in FIELDS)
def proposal(scene):
    return consume(proposal_steps(scene))

def proposal_steps(scene,cancelled=lambda:False):
    from building_creator.blender.road_runtime import proposal_steps as steps
    return (yield from steps(scene,cancelled,fields=FIELDS,compute=compute_junction,input_reader=inputs))
