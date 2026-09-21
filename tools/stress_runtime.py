"""Repeatable pure planning benchmark for the committed stress target families."""
from pathlib import Path
import sys
import time
import json
import copy
import argparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from building_creator.profiles.authoring import create_blueprint
from building_creator.generators.building import BuildingGenerator
from building_creator.core.contracts.generation import GenerationContext,PlanDiffService
from building_creator.generators.mep.routing import route
from building_creator.core.values import digest, stable_id
from building_creator.generators.vegetation.placement import scatter
from building_creator.generators.destruction.fracture import fracture_mesh
from building_creator.generators.geometry import box, combine


def measure(name,fn):
    start=time.perf_counter(); result=fn()
    print(json.dumps({'scenario':name,'elapsed_ms':round((time.perf_counter()-start)*1000,3),**result}))


def highrise():
    bp=create_blueprint(parameters={'building.floor_count':100,'facade.bays':6,'balcony.enabled':False,'vegetation.count':0})
    plan=BuildingGenerator().generate(GenerationContext(bp))
    second=BuildingGenerator().generate(GenerationContext(bp))
    assert plan.hash==second.hash
    assert not PlanDiffService().diff(plan,second).changes
    return {'components':len(plan.components),'plan_hash':plan.hash,'serialized_bytes':len(bp.dumps().encode())}


def mep():
    lengths=[]
    for i in range(1000):
        points=route([i*.5,0,30],[i*.5,0,0],pins=[[i*.5,-1,30]])
        lengths.append(len(points))
    return {'ports':1000,'route_nodes':sum(lengths)}


def vegetation():
    polygon=[[-5,-3],[5,-3],[5,3],[-5,3]]
    surfaces=[{'id':'landscape','role':'SITE.PLANTING',
               'polygon':[[10,0],[210,0],[210,200],[10,200]]}]
    start=time.perf_counter()
    result=scatter(polygon,25000,seed=74,surfaces=surfaces,spacing=.5)
    assert len(result['positions'])==25000
    plan_ms=(time.perf_counter()-start)*1000
    assert result==scatter(polygon,25000,seed=74,surfaces=surfaces,spacing=.5)
    start=time.perf_counter()
    blocked=scatter(polygon,25000,seed=74,surfaces=surfaces,
                    clearances=[([-1000,-1000,-10],[1000,1000,10])])
    mask_ms=(time.perf_counter()-start)*1000
    assert blocked['metrics']['examined']==100000 and not blocked['positions']
    return {'candidate_points':100000,'instance_budget':25000,
            'plan_build_ms':round(plan_ms,3),'mask_eval_ms':round(mask_ms,3),
            'placement_hash':digest(result),'accepted':result['metrics']['accepted'],
            'evaluated_for_accepted':result['metrics']['examined'],
            'blender_apply_ms':None,'execution_scope':'PURE_DOMAIN_ONLY'}


def destruction():
    start=time.perf_counter()
    blueprint=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,
        'vegetation.count':0,'destruction.enabled':True})
    def regions(document):
        document['parameters']['authoring.mode']='MANUAL'
        template=next(c for c in document['components'].values() if c['component_type']=='DAMAGE')
        document['components'].pop(template['component_id'])
        for i in range(100):
            component=copy.deepcopy(template)
            cid=stable_id('cmp',document['building_id'],'stress.damage',i)
            component.update(component_id=cid,slot_key='stress.damage.'+str(i),anchors=[],ports=[],clearances=[])
            component['transform']['position']=[(i%10)*.2,-4,(i//10)*.2]
            document['components'][cid]=component
    blueprint=blueprint.edited(regions)
    generator=BuildingGenerator()
    plan=generator.generate(GenerationContext(blueprint))
    assert sum(c.payload['component']['component_type']=='DAMAGE' for c in plan.components)==100
    assert generator.generate(GenerationContext(blueprint)).hash==plan.hash
    authoring_ms=(time.perf_counter()-start)*1000
    # Explicit simulation construction: 100 convex regions x 50 bounded cells.
    # This is fracture math, not Blender rigid-body or scene-apply timing.
    start=time.perf_counter()
    hashes=[]
    fragments=0
    for index in range(100):
        source=combine([box((2+index*.01,3,1))])
        pieces=fracture_mesh(source,(5,5,2),max_fragments=50)
        assert len(pieces)==50
        hashes.append(digest(pieces))
        fragments+=len(pieces)
    simulation_ms=(time.perf_counter()-start)*1000
    for index,expected in enumerate(hashes):
        source=combine([box((2+index*.01,3,1))])
        assert digest(fracture_mesh(source,(5,5,2),max_fragments=50))==expected
    try:
        fracture_mesh(source,(5,5,3),max_fragments=50)
    except ValueError:
        bounded=True
    else:
        bounded=False
    assert bounded and fragments==5000
    return {'damage_regions':100,'fracture_candidates':5000,'fragments':fragments,
            'authoring_plan_ms':round(authoring_ms,3),'simulation_build_ms':round(simulation_ms,3),
            'fracture_hash':digest(hashes),'blender_apply_ms':None,'execution_scope':'PURE_DOMAIN_ONLY'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scenario',choices=('all','highrise','mep','vegetation','destruction'),default='all')
    selected=parser.parse_args().scenario
    for name,fn in [('highrise',highrise),('mep',mep),('vegetation',vegetation),('destruction',destruction)]:
        if selected in ('all',name):
            measure('BC_STRESS_'+name.upper(),fn)
