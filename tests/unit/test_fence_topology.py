import unittest,json
from copy import deepcopy
from test_fences import fixture as occupied,create
from test_shared_fences import fixture as adjacent
from building_creator.application.commands.fences import propose as fence
from building_creator.application.commands.parcels import edit
from building_creator.core.fences import layout
from building_creator.core.fence_topology import KEY,semantic
from building_creator.core.environment import EnvironmentDocument
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.core.values import canonical_json

def split_fixture():
    e,c,p,s=occupied();q=create(e,c,p,s);assert not q['blocked'],q['report'];e=q['environment']
    poly=e.data['parcels'][p]['polygon'];x0=min(v[0] for v in poly);x1=max(v[0] for v in poly);y=max(v[1] for v in poly)-3.5
    return e,c,p,s,[[x0,y],[x1,y]]

def merge_fixture():
    e,c,pids=adjacent()
    for pid,active in [(pids[0],(0,2,3)),(pids[1],(0,2))]:
        q=fence(e,c,pid,'CREATE',gate_kind='NONE',omitted=True,sample=lambda q:0);assert not q['blocked'],q['report'];e=q['environment']
        for i in active:
            q=fence(e,c,pid,'EDIT',edge=i,scope='EDGE',gate_kind='KEEP',sample=lambda q:0);assert not q['blocked'],q['report'];e=q['environment']
    return e,c,pids

class FenceTopologyTests(unittest.TestCase):
    def test_unchanged_gate_edge_preserves_exact_fraction_and_opaque_values(self):
        from building_creator.generators.environment import hillside
        from building_creator.core.city import CityDocument
        from building_creator.core.values import new_id
        from building_creator.application.commands.village import group_existing
        from building_creator.application.commands.roads import propose as road
        from building_creator.application.commands.road_frontage import propose as frontage
        e=hillside(size=128,road=False);g=next(iter(e.data['grounds']))
        e=e.edited(lambda d:(d['vegetation'].clear(),d['grounds'][g].update(slope=[0,0],amplitude=0)))
        e,c,v=group_existing(e,CityDocument(),'Exact gate',pivot=[0,0,0]);r=next(iter(e.data['regions']))
        q=road(e,c,'',r,'CREATE',position=[-56,0,.06],end_position=[56,0,.06],width=4,sidewalk=1);self.assertFalse(q['blocked'])
        e,c,rep=frontage(q['environment'],q['city'],r,q['report']['road_id'],offset=8,width=20,depth=24,setback=2)
        p=rep[0]['parcel_id'];parcel=e.data['parcels'][p];sid=new_id('site');front=parcel['extensions']['org.buildingcreator.road_frontage']['entry']
        site={k:parcel[k] for k in ('ground_id','owner_id','frame_id')};site.update(parcel_id=p,polygon=[[-41,15],[-35,15],[-35,19],[-41,19]],height=0,blend=1,access=[[*front['road_edge'],.15],[-38,17,0]])
        e=e.edited(lambda d:d['sites'].__setitem__(sid,site));q=create(e,c,p,sid);self.assertFalse(q['blocked'],q['report']);e=q['environment'];fid=q['report']['fence_id']
        e=e.edited(lambda d:d['fences'][fid]['gate'].update(future={'exact':[.5,'keep']}));old=deepcopy(e.data['fences'][fid]['gate']);raw=e.dumps()
        d,_,_=edit(e,c,r,p,'SPLIT',cut=[[-48,24],[-28,24]],sample=lambda f,q:0)
        self.assertEqual(raw,e.dumps());self.assertEqual(old,next(f['gate'] for f in d.data['fences'].values() if f.get('gate')))

    def test_trapezoid_concave_and_clockwise_boundaries_keep_valid_fence_results(self):
        from test_parcels import fixture
        shapes=[([[-24,-20],[0,-20],[-4,10],[-20,10]],'Y',0),([[-24,-20],[0,-20],[0,-10],[-6,-10],[-6,10],[-24,10]],'X',-12),(list(reversed([[-24,-20],[0,-20],[0,10],[-24,10]])),'Y',0)]
        for polygon,axis,value in shapes:
            with self.subTest(polygon=polygon):
                e,c,r,g,v=fixture();e,c,rep=edit(e,c,r,None,'CREATE',kind='POLYGON',points=polygon);pid=rep[0]['parcel_id']
                q=fence(e,c,pid,'CREATE',sample=lambda q:0);self.assertFalse(q['blocked'],q['report']);e=q['environment'];cut=[];index=0 if axis=='X' else 1
                for a,b in zip(polygon,polygon[1:]+polygon[:1]):
                    if min(a[index],b[index])<value<max(a[index],b[index]):
                        t=(value-a[index])/(b[index]-a[index]);cut.append([a[i]+t*(b[i]-a[i]) for i in (0,1)])
                self.assertEqual(2,len(cut));d,_,report=edit(e,c,r,pid,'SPLIT',cut=cut,sample=lambda f,q:0)
                self.assertEqual(2,len(d.data['fences']));self.assertTrue(report[0]['attachment_changes']['parts']);EnvironmentGenerator().generate(d)

    def test_split_occupied_keeps_gate_site_parts_and_all_other_plan_geometry(self):
        e,c,p,s,cut=split_fixture();raw=e.dumps();old_plan=EnvironmentGenerator().generate(e);gate=next(iter(e.data['fences'].values()))['gate']['gate_id']
        d,t,report=edit(e,c,e.data['parcels'][p]['region_id'],p,'SPLIT',cut=cut,sample=lambda f,q:0)
        self.assertEqual(raw,e.dumps());self.assertEqual(c.dumps(),t.dumps());self.assertEqual('1.26.0',d.data['version']);self.assertEqual(2,len(d.data['fences']))
        self.assertEqual(e.data['sites'][s],d.data['sites'][s]);self.assertEqual(gate,next(f['gate']['gate_id'] for f in d.data['fences'].values() if f.get('gate')))
        change=report[0]['attachment_changes'];self.assertTrue(any(v['retained_exact_geometry'] for v in change['parts']))
        plan=EnvironmentGenerator().generate(d);allowed={'parcel:'+r['parcel_id'] for r in report}|set(change['removed_components'])|set(change['retained_components'])
        for entry in old_plan.components:
            if entry.component['semantic'] not in allowed:self.assertEqual(entry.hash,plan.by_id[entry.component_id].hash)
        for row in change['parts']:
            if row['retained_exact_geometry']:
                a=next(v for v in old_plan.components if v.component['semantic']==row['semantic']);self.assertEqual(a.hash,plan.by_id[a.component_id].hash)
        self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps())

    def test_merge_namespaces_survive_without_duplicate_physical_part_IDs(self):
        e,c,ids=merge_fixture();before=e.dumps();old_fences=deepcopy(e.data['fences']);d,_,report=edit(e,c,e.data['parcels'][ids[0]]['region_id'],ids[0],'MERGE',merge_id=ids[1],sample=lambda f,q:0)
        self.assertEqual(before,e.dumps());self.assertEqual(1,len(d.data['fences']));self.assertEqual(2,len(d.data['parcels']))
        f=next(iter(d.data['fences'].values()));parts=layout(d.data,f);self.assertEqual(len(parts),len({semantic(f,p) for p in parts}))
        self.assertEqual(canonical_json(old_fences),d.data['extensions'][KEY]['history'][-1]['source_records_json'])
        self.assertTrue(set(old_fences)<=set(d.data['extensions'][KEY]['namespaces']))
        self.assertTrue(report[0]['attachment_changes']['source_records_archived']);EnvironmentGenerator().generate(d)

    def test_protection_shared_neighbor_and_missing_support_are_explicit_blocks(self):
        e,c,p,s,cut=split_fixture();fid=next(iter(e.data['fences']))
        for flag in ('locked','detached','user_modified','overrides'):
            locked=e.edited(lambda d:d['fences'][fid].update({flag:True}))
            with self.assertRaisesRegex(ValueError,fid):edit(locked,c,e.data['parcels'][p]['region_id'],p,'SPLIT',cut=cut,sample=lambda f,q:0)
        with self.assertRaisesRegex(ValueError,'접지'):edit(e,c,e.data['parcels'][p]['region_id'],p,'SPLIT',cut=cut)
        from test_shared_fences import create as shared
        e,c,ids=adjacent();q=shared(e,c,ids);self.assertFalse(q['blocked']);e=q['environment'];fid=q['report']['fence_id']
        with self.assertRaisesRegex(ValueError,fid):edit(e,c,e.data['parcels'][ids[0]]['region_id'],ids[0],'SPLIT',cut=[[-24,0],[-8,0]],sample=lambda f,q:0)

    def test_opaque_records_and_future_reader_version_remain_safe(self):
        e,c,p,s,cut=split_fixture();fid=next(iter(e.data['fences']));e=e.edited(lambda v:v['fences'][fid].update(future={'literal':fid,'unknown':[1,True]}))
        d,_,_=edit(e,c,e.data['parcels'][p]['region_id'],p,'SPLIT',cut=cut,sample=lambda f,q:0)
        self.assertTrue(all(f['future']=={'literal':fid,'unknown':[1,True]} for f in d.data['fences'].values()))
        unknown=d.to_dict();unknown['extensions'][KEY]['version']='9.0.0';future=EnvironmentDocument(unknown);self.assertTrue(future.read_only);self.assertEqual(unknown,future.to_dict())
        unknown=d.to_dict();next(iter(unknown['fences'].values()))['extensions'][KEY]['version']='9.0.0';future=EnvironmentDocument(unknown);self.assertTrue(future.read_only);self.assertEqual(unknown,future.to_dict())
        from pathlib import Path
        old=Path(__file__).resolve().parents[2]/'.local/environment-v1/full-goal-20261025/installed-0.8.51-before-0.8.52/core/environment.py'
        namespace={'__name__':'old_051_environment'};exec(compile(old.read_text(encoding='utf8'),str(old),'exec'),namespace)
        legacy=namespace['EnvironmentDocument'].loads(d.dumps());self.assertTrue(legacy.read_only);self.assertEqual(d.dumps(),legacy.dumps())

    def test_bundle_imports_have_independent_namespaces_and_preserved_local_geometry(self):
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.city import CityDocument
        e,c,p,s,cut=split_fixture();d,_,_=edit(e,c,e.data['parcels'][p]['region_id'],p,'SPLIT',cut=cut,sample=lambda f,q:0)
        owner=d.data['parcels'][p]['owner_id'];preset=capture(d,c,owner,{})
        a,ac,_,_=merge(EnvironmentDocument(),CityDocument(),preset,[100,0,0]);b,bc,_,_=merge(a,ac,preset,[200,0,0])
        namespaces=[set(semantic(f,v) for f in b.data['fences'].values() if f['owner_id']==vid for v in layout(b.data,f)) for vid in b.data['villages']]
        self.assertEqual(2,len(namespaces));self.assertTrue(namespaces[0].isdisjoint(namespaces[1]));EnvironmentGenerator().generate(b)
