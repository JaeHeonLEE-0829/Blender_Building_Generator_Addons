import unittest
from copy import deepcopy
from test_parcels import fixture
from building_creator.application.commands.parcels import edit,shape
from building_creator.application.commands.parcel_layout import propose
from building_creator.application.commands.road_frontage import propose as frontage
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.core.design_identity import imported,rebase,KEY as RNG
from building_creator.core.parcel_layout import KEY,choose
from building_creator.core.values import new_id
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.city import footprint
from building_creator.generators.building import BuildingGenerator
from building_creator.core.contracts.generation import GenerationContext
from building_creator.profiles.authoring import create_blueprint

def items():
    result=[]
    for i in range(2):
        source=create_blueprint('HOUSE',parameters={'site.width':6+i,'site.depth':5,'building.floor_count':1+i,'facade.bays':1,'vegetation.count':0})
        source=imported(source,source.building_id);bp,plan,_=BuildingService(None,Diagnostics()).prepare(source)
        result.append({'key':f'preset:{i}.json','name':f'House {i}','weight':1,'checksum':str(i),'blueprint':bp,'plan':plan})
    return result

def scene():
    e,c,r,g,v=fixture();ids=[]
    for x in (-15,15):
        e,c,report=edit(e,c,r,None,'CREATE',points=shape('RECTANGLE',[x,3],26,26,26,0));ids.append(report[0]['parcel_id'])
    return e,c,ids,r,g,v

class LayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.sources=items()
    def test_weighted_determinism_order_and_fresh_ids_do_not_change_results(self):
        e,c,ids,*_=scene();a=propose(e,c,ids,self.sources,42);b=propose(e,c,list(reversed(ids)),list(reversed(self.sources)),42)
        self.assertFalse(a['blocked'],a['report']);self.assertFalse(b['blocked'])
        pose=lambda p:{r['parcel_id']:(r['preset_key'],r['position'],r['yaw']) for r in p['report']}
        self.assertEqual(pose(a),pose(b));self.assertNotEqual(set(a['blueprints']),set(b['blueprints']))
        self.assertTrue(all(a['environment'].data['sites'][r['site_id']]['parcel_id']==r['parcel_id'] for r in a['report']))
        self.assertEqual(e.data['parcels'],a['environment'].data['parcels'])
    def test_zero_weights_and_no_fallback_when_selected_design_does_not_fit(self):
        e,c,ids,*_=scene();values=deepcopy(self.sources);values[0]['weight']=0
        p=propose(e,c,ids,values,42);self.assertTrue(all(r['preset_key']==values[1]['key'] for r in p['report']))
        large=create_blueprint('HOUSE',parameters={'site.width':32,'site.depth':30,'building.floor_count':1,'facade.bays':1,'vegetation.count':0});large=imported(large,large.building_id);bp,plan,_=BuildingService(None,Diagnostics()).prepare(large)
        values[1].update(blueprint=bp,plan=plan);p=propose(e,c,ids,values,42)
        self.assertTrue(p['blocked']);self.assertTrue(all(r['reasons'] and r['preset_key']==values[1]['key'] for r in p['report']))
        for weights in ((0,0),(-1,1),(float('nan'),1)):
            for item,w in zip(values,weights):item['weight']=w
            with self.assertRaises(ValueError):propose(e,c,ids,values,42)
    def test_seed_changes_distribution_but_not_ids_or_processing_order(self):
        result={choose(self.sources,seed,'fixed')['key'] for seed in range(20)};self.assertEqual(2,len(result))
    def test_occupied_missing_locked_and_user_modified_are_explicit(self):
        e,c,ids,r,g,v=scene();p=propose(e,c,ids,self.sources,42);q=propose(p['environment'],p['city'],ids,self.sources,42)
        self.assertTrue(q['blocked']);self.assertTrue(all(x['reasons'] for x in q['report']))
        for flag in ('locked','detached','user_modified','overrides'):
            bad=e.edited(lambda d:d['parcels'][ids[0]].update({flag:True}));p=propose(bad,c,ids+['parcel_missing'],self.sources,42)
            self.assertTrue(p['blocked']);self.assertEqual(3,len(p['report']));self.assertTrue(next(x for x in p['report'] if x['parcel_id']==ids[0])['reasons'])
    def test_actual_geometry_and_access_clearance_not_only_site_dimensions(self):
        e,c,ids,*_=scene();values=deepcopy(self.sources)
        from building_creator.core.contracts.generation import GenerationPlan,PlannedComponent
        old=values[0]['plan'];components=[]
        for i,x in enumerate(old.components):
            p=x.payload
            if i==0 and p['geometry']['kind']=='MESH':p['geometry']['vertices'][0][0]=500
            components.append(PlannedComponent.create(p['component'],p['geometry']))
        values[0]['plan']=GenerationPlan(old.building_id,old.input_hash,tuple(components));values[1]['weight']=0
        p=propose(e,c,ids,values,42);self.assertTrue(p['blocked']);self.assertTrue(all(any('실제 형상' in s for s in r['reasons']) for r in p['report']))
    def test_road_frontage_orientation_and_changed_reference_no_guessing(self):
        e,c,ids,r,g,v=scene();e=e.edited(lambda d:d['parcels'].clear());road=new_id('road')
        e=e.edited(lambda d:d['roads'].__setitem__(road,{'ground_id':g,'frame_id':d['grounds'][g]['frame_id'],'owner_id':v,'points':[[-30,-15,0],[30,-15,0]],'width':4,'sidewalk':1}))
        e,c,rep=frontage(e,c,r,road,width=26,depth=25,offset=2,count=2,gap=2,entry_angle=10);self.assertFalse(any(x['reasons'] for x in rep));ids=list(e.data['parcels'])
        p=propose(e,c,ids,self.sources,42);self.assertFalse(p['blocked'],p['report'])
        e=e.edited(lambda d:d['roads'][road].update(width=3));q=propose(e,c,ids,self.sources,42);self.assertTrue(q['blocked']);self.assertTrue(all(any('변경' in s for s in r['reasons']) for r in q['report']))
    def test_shared_within_owner_new_batches_independent_and_unknown_values_preserved(self):
        e,c,ids,*_=scene();values=deepcopy(self.sources);values[1]['weight']=0
        e=e.edited(lambda d:d['parcels'][ids[0]].update(future={'keep':[1,True,16]}));p=propose(e,c,ids,values,42)
        self.assertFalse(p['blocked']);self.assertEqual(1,len(p['blueprints']));self.assertEqual({'keep':[1,True,16]},p['environment'].data['parcels'][ids[0]]['future'])
        self.assertTrue(all(KEY in v['extensions'] and v['extensions'][KEY]['seed']==42 for v in p['city'].data['placements'].values()))
    def test_rng_namespace_regeneration_and_edit_preserve_real_identity(self):
        bp=self.sources[0]['blueprint'];a=imported(bp,new_id('bldg'));b=imported(bp,new_id('bldg'));service=BuildingService(None,Diagnostics())
        a,pa,_=service.prepare(a);b,pb,_=service.prepare(b)
        geom=lambda plan:sorted((x.component.get('slot_key',''),x.geometry_value('vertices'),x.geometry_value('visible')) for x in plan.components)
        self.assertEqual(geom(pa),geom(pb));self.assertEqual(pa.hash,service.prepare(a,pa)[1].hash)
        self.assertEqual(geom(pa),geom(BuildingGenerator().generate(GenerationContext(a))))
        changed=a.edited(lambda d:d['parameters'].update({'building.floor_count':3}));changed,pc,_=service.prepare(changed,pa)
        self.assertEqual(a.building_id,changed.building_id);self.assertEqual(a.to_dict()['extensions'][RNG],changed.to_dict()['extensions'][RNG])
        self.assertFalse(changed.read_only);self.assertNotEqual(geom(pa),geom(pc))
        future=a.to_dict();future['extensions'][RNG]['version']='99.0.0';self.assertTrue(BuildingBlueprint(future).read_only)

if __name__=='__main__':unittest.main()
