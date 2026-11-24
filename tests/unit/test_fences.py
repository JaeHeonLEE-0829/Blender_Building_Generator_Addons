import unittest,json,math
from copy import deepcopy
from test_road_frontage import setup
from building_creator.application.commands.road_frontage import propose as frontage
from building_creator.application.commands.fences import propose
from building_creator.core.values import new_id
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.fences import layout,ordered_edges
from building_creator.generators.environment import EnvironmentGenerator

def fixture(width=16,depth=16):
    e,c,r,g,v,road=setup();e,c,rep=frontage(e,c,r,road,offset=8,width=width,depth=depth,setback=2)
    assert not rep[0]['reasons'],rep
    pid=rep[0]['parcel_id'];p=e.data['parcels'][pid];poly=p['polygon'];center=[sum(q[i] for q in poly)/4 for i in (0,1)];sid=new_id('site')
    front=p['extensions']['org.buildingcreator.road_frontage']['entry']
    site={k:p[k] for k in ('ground_id','owner_id','frame_id')};site.update(parcel_id=pid,polygon=[[center[0]+x,center[1]+y] for x,y in ((-3,-2),(3,-2),(3,2),(-3,2))],height=0,blend=1,access=[[*front['road_edge'],.15],[*center,0]])
    e=e.edited(lambda d:d['sites'].__setitem__(sid,site));return e,c,pid,sid

def create(e,c,p,s,**kw):return propose(e,c,p,'CREATE',gate_kind='SWING',site_id=s,sample=lambda q:0,**kw)

class FenceTests(unittest.TestCase):
    def test_village_lock_and_unsupported_bundle_cannot_drop_attachments(self):
        from building_creator.application.commands.village import transform,merge
        from building_creator.core.values import digest
        e,c,p,s=fixture();q=create(e,c,p,s);d=q['environment'];fid=q['report']['fence_id'];owner=d.data['parcels'][p]['owner_id']
        locked=d.edited(lambda v:v['fences'][fid].update(locked=True))
        with self.assertRaisesRegex(ValueError,'보호된'):transform(locked,owner,[100,0,0],0)
        payload={'environment':d.to_dict(),'city':c.to_dict(),'blueprints':{}}
        preset={'format':'org.buildingcreator.village_preset','version':'1.0.0','payload':payload,'sha256':digest(payload)}
        with self.assertRaisesRegex(ValueError,'자원 묶음'):merge(e,c,preset,[100,0,0])
    def test_exact_validation_cache_never_hides_dependency_or_opaque_changes(self):
        from building_creator.core.fences import _validated
        e,c,p,s=fixture();q=create(e,c,p,s);d=q['environment'];raw=d.dumps();before=_validated.cache_info()
        for _ in range(4):self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps())
        self.assertGreater(_validated.cache_info().hits,before.hits)
        fid=q['report']['fence_id'];edge=next(iter(d.data['fences'][fid]['edges']))
        locked=d.edited(lambda v:v['fences'][fid]['edges'][edge].update(locked=True))
        with self.assertRaisesRegex(ValueError,'담장 경계'):propose(locked,c,p,'EDIT',gate_kind='KEEP',sample=lambda q:0)
        with self.assertRaises(ValueError):d.edited(lambda v:v['sites'][s]['access'][0].__setitem__(0,100))
        self.assertEqual(raw,d.dumps())
    def test_three_actual_kits_and_both_gate_assets(self):
        from building_creator.generators.fences import geometry
        from building_creator.assets.fence_kits import registry
        versions=[asset.project('version')['version'] for asset in registry().all()]
        self.assertCountEqual(['1.0.0']*14+['1.1.0']*3,versions)
        for kit in ('CONCRETE','METAL','WOOD'):
            for gate in ('SWING','SLIDE'):
                e,c,p,s=fixture();q=propose(e,c,p,'CREATE',kit=kit,gate_kind=gate,site_id=s,sample=lambda q:0)
                self.assertFalse(q['blocked'],q['report']);f=q['report']['after'];parts=q['report']['parts'];self.assertTrue({'PANEL','POST','CORNER','END',gate}<=set(v['role'] for v in parts))
                for part in parts:
                    g=geometry(part,f['samples'][part['part_id']]);self.assertTrue(g['faces']);self.assertTrue(g['boundary_asset']['binding']['content_hash']);self.assertEqual(2,len(g['boundary_asset']['ports']))
    def test_stable_order_ids_raw_unknown_and_real_plan_only_additions(self):
        e,c,p,s=fixture();raw=e.dumps();gen=EnvironmentGenerator();old=gen.generate(e);q=create(e,c,p,s);self.assertFalse(q['blocked'],q['report']);d=q['environment'];plan=gen.generate(d)
        for x in old.components:self.assertEqual(x.hash,plan.by_id[x.component_id].hash)
        self.assertEqual(raw,e.dumps());self.assertEqual(0,gen.metrics['terrain_generated'])
        f=q['report']['after'];ids=[x['part_id'] for x in layout(d.data,f)];loaded=EnvironmentDocument.loads(d.dumps());self.assertEqual(ids,[x['part_id'] for x in layout(loaded.data,loaded.data['fences'][f['fence_id']])])
        d=d.edited(lambda v:v['fences'][f['fence_id']].update(future={'nested':[1,True]}));u=propose(d,c,p,'EDIT',gate_kind='KEEP',height=1.4,sample=lambda q:0)
        self.assertFalse(u['blocked'],u['report']);self.assertEqual({'nested':[1,True]},u['report']['after']['future']);self.assertEqual(f['fence_id'],u['report']['after']['fence_id'])
    def test_duplicate_invalid_entry_gate_and_blocked_atomic_proposal(self):
        e,c,p,s=fixture();q=create(e,c,p,s);d=q['environment']
        with self.assertRaisesRegex(ValueError,'이미'):create(d,c,p,s)
        for kw in ({'gate_position':.1},{'gate_width':2.1,'gate_position':.65},{'height':3},{'inset':7},{'site_id':'missing'},{'gate_kind':'NONE'}):
            args={'gate_kind':'SWING','site_id':s,**kw};u=propose(e,c,p,'CREATE',sample=lambda q:0,**args);self.assertTrue(u['blocked'],u['report']);self.assertEqual(e.dumps(),u['environment'].dumps())
    def test_locks_and_attachments_block(self):
        e,c,p,s=fixture()
        for k in ('locked','detached','user_modified','overrides'):
            d=e.edited(lambda v:v['parcels'][p].update({k:True}))
            with self.assertRaisesRegex(ValueError,'잠금'):create(d,c,p,s)
        q=create(e,c,p,s);fid=q['report']['fence_id'];d=q['environment'].edited(lambda v:v['fences'][fid]['edges'][next(iter(v['fences'][fid]['edges']))].update(future={'keep':1}))
        with self.assertRaisesRegex(ValueError,'부착물'):propose(d,c,p,'REMOVE')
    def test_parcel_edit_delete_split_block_and_support_changes_block(self):
        from building_creator.application.commands.parcels import edit
        e,c,p,s=fixture();q=create(e,c,p,s);d=q['environment'];region=d.data['parcels'][p]['region_id']
        with self.assertRaisesRegex(ValueError,'담장'):d.edited(lambda v:v['parcels'][p]['polygon'][0].__setitem__(0,v['parcels'][p]['polygon'][0][0]+.1))
        for action,args in [('REMOVE',{}),('MOVE',{'index':0,'position':[-19,5]})]:
            try:
                u,_,rep=edit(d,c,region,p,action,**args);self.assertTrue(rep[0]['reasons']);self.assertEqual(d.dumps(),u.dumps())
            except ValueError:pass
        with self.assertRaisesRegex(ValueError,'의존성'):d.edited(lambda v:v['grounds'][d.data['parcels'][p]['ground_id']].update(amplitude=.1))
    def test_shared_boundary_omission_and_no_duplicate(self):
        from test_parcels import fixture as empty,create as parcel
        e,c,r,g,v=empty();e,c,p=parcel(e,c,r,[[-8,-8],[0,-8],[0,8],[-8,8]]);e,c,p2=parcel(e,c,r,[[0,-8],[8,-8],[8,8],[0,8]])
        q=propose(e,c,p,'CREATE',sample=lambda q:0);self.assertTrue(q['blocked']);self.assertTrue(any('공유' in s for s in q['report']['reasons']))
        q=propose(e,c,p,'CREATE',omitted=True,sample=lambda q:0);self.assertFalse(q['blocked'],q['report'])
        u=propose(q['environment'],c,p,'EDIT',edge=0,scope='EDGE',gate_kind='KEEP',sample=lambda q:0);self.assertFalse(u['blocked'],u['report'])
    def test_slope_steps_clearance_and_invalid_samples(self):
        e,c,p,s=fixture()
        for mode in ('FOLLOW','STEP'):
            q=propose(e,c,p,'CREATE',gate_kind='SWING',site_id=s,mode=mode,sample=lambda q:q[0]*.3);self.assertTrue(q['blocked'])
        q=create(e,c,p,s);d=q['environment'];fid=q['report']['fence_id'];part=next(iter(d.data['fences'][fid]['samples']))
        with self.assertRaises(ValueError):d.edited(lambda v:v['fences'][fid]['samples'][part].append(0))
    def test_existing_vegetation_and_protected_site_block(self):
        e,c,p,s=fixture();q=create(e,c,p,s);d=q['environment'];f=q['report']['after'];part=next(v for v in q['report']['parts'] if v['role']=='PANEL');mid=[(part['a'][i]+part['b'][i])/2 for i in (0,1)]
        sid=new_id('site');old=d.data['sites'][s]
        with self.assertRaisesRegex(ValueError,'의존성|충돌'):d.edited(lambda v:v['sites'].__setitem__(sid,{**old,'polygon':[[mid[0]+x,mid[1]+y] for x,y in ((-.2,-.2),(.2,-.2),(.2,.2),(-.2,.2))]}))
    def test_existing_plant_variation_and_exclusion_records_preserved_or_conflict(self):
        from building_creator.core.vegetation import freeze,KEY
        e,c,p,s=fixture();q=create(e,c,p,s);part=next(v for v in q['report']['parts'] if v['role']=='PANEL');mid=[(part['a'][i]+part['b'][i])/2 for i in (0,1)];gid=e.data['parcels'][p]['ground_id'];parcel=e.data['parcels'][p]
        settings=freeze({'seed':7,'density':.01,'mix':[1,0,0,0],'exclusions':[],'owner_id':parcel['owner_id'],'frame_id':parcel['frame_id']},{'TREE':[[*mid,0,1,.4,2,'locked-existing-tree']]})
        settings['extensions'][KEY]['entities']['locked-existing-tree']={'locked':True,'future':{'keep':[9]}};settings['extensions'][KEY]['removed']['excluded']={'point':[25,25,0,1,0,1,'excluded']}
        d=e.edited(lambda v:v['vegetation'].__setitem__(gid,settings));raw=d.dumps();u=create(d,c,p,s);self.assertTrue(u['blocked']);self.assertTrue(any('식생' in reason for reason in u['report']['reasons']));self.assertEqual(raw,d.dumps())
        settings=freeze(settings,{'TREE':[[25,25,0,1,.4,2,'locked-existing-tree']]});d=e.edited(lambda v:v['vegetation'].__setitem__(gid,settings));u=create(d,c,p,s);self.assertFalse(u['blocked'],u['report']);self.assertEqual(settings,u['environment'].data['vegetation'][gid])

if __name__=='__main__':unittest.main()
