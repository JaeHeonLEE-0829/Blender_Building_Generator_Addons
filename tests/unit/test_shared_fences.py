import unittest
from copy import deepcopy
from test_parcels import fixture as empty,create as parcel
from building_creator.application.commands.shared_fences import propose
from building_creator.application.commands.fences import propose as independent
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.fences import layout
from building_creator.core.values import new_id
from building_creator.generators.environment import EnvironmentGenerator

def fixture():
    e,c,r,g,v=empty();ids=[]
    for x in (-24,-8,8):e,c,p=parcel(e,c,r,[[x,-12],[x+16,-12],[x+16,12],[x,12]]);ids.append(p)
    return e,c,ids
def create(e,c,ids,index=0,**kwargs):return propose(e,c,ids[index],1,ids[index+1],3,'CREATE',sample=lambda q:0,**kwargs)
def edit(e,c,fid,**kwargs):
    f=e.data['fences'][fid];a,b=f['shared']['members'];ps=e.data['parcels']
    return propose(e,c,a['parcel_id'],ps[a['parcel_id']]['point_ids'].index(a['points'][0]),b['parcel_id'],ps[b['parcel_id']]['point_ids'].index(b['points'][0]),'EDIT',fence_id=fid,sample=lambda q:0,**kwargs)

class SharedFenceTests(unittest.TestCase):
    def test_two_shared_boundaries_real_parts_stable_single_authority(self):
        e,c,ids=fixture();raw=e.dumps();gen=EnvironmentGenerator();old=gen.generate(e)
        a=create(e,c,ids);self.assertFalse(a['blocked'],a['report']);fid=a['report']['fence_id'];d=a['environment'];b=create(d,c,ids,1);self.assertFalse(b['blocked'],b['report']);d=b['environment'];plan=gen.generate(d)
        self.assertEqual('1.11.0',d.data['version']);self.assertEqual(2,len(d.data['fences']));self.assertEqual(e.data['parcels'],d.data['parcels']);self.assertEqual(raw,e.dumps());self.assertEqual(c.dumps(),a['city'].dumps())
        for v in old.components:self.assertEqual(v.hash,plan.by_id[v.component_id].hash)
        parts=layout(d.data,d.data['fences'][fid]);self.assertEqual({'END','PANEL','POST'},{p['role'] for p in parts});self.assertEqual(len(parts),sum(v.component['semantic'].startswith('fence:'+fid+':') for v in plan.components))
        q=edit(d,c,fid,height=1.5,kit='WOOD',inset=.25);self.assertFalse(q['blocked'],q['report']);self.assertEqual({p['part_id'] for p in parts},{p['part_id'] for p in q['report']['parts']});self.assertEqual(d.data['fences'][b['report']['fence_id']],q['environment'].data['fences'][b['report']['fence_id']])
    def test_duplicate_reverse_selection_and_no_silent_retarget(self):
        e,c,ids=fixture();q=create(e,c,ids);d=q['environment'];fid=q['report']['fence_id'];raw=d.dumps()
        for args in [(ids[0],1,ids[1],3),(ids[1],3,ids[0],1)]:
            p=propose(d,c,*args,'CREATE',sample=lambda q:0);self.assertTrue(p['blocked']);self.assertEqual(raw,p['environment'].dumps());self.assertTrue(any('중복' in s for s in p['report']['reasons']))
        p=propose(d,c,ids[1],1,ids[2],3,'EDIT',fence_id=fid,sample=lambda q:0);self.assertTrue(p['blocked']);self.assertTrue(any('대상' in s for s in p['report']['reasons']))
    def test_partial_disjoint_point_cross_owner_references_and_gate_block(self):
        e,c,ids=fixture();a,b=ids[:2]
        cases=[(a,0,b,0),(a,2,ids[2],0)]
        for args in cases:self.assertTrue(propose(e,c,*args,'CREATE',sample=lambda q:0)['blocked'])
        d=e.edited(lambda v:v['parcels'][b].update(polygon=[[-8,0],[8,0],[8,12],[-8,12]]))
        p=create(d,c,ids);self.assertTrue(p['blocked']);self.assertTrue(any('부분 공유' in s for s in p['report']['reasons']))
        p=create(e,c,ids,gate_kind='SWING');self.assertTrue(p['blocked']);self.assertTrue(any('대문' in s for s in p['report']['reasons']))
        # Different ownership must be reported before any guessed conversion.
        raw=e.to_dict();other=new_id('vlg');frame=new_id('frame');gid=new_id('gnd');region=new_id('region');source=raw['parcels'][b]
        raw['villages'][other]={'name':'Other','frame_id':frame};raw['frames'][frame]={'owner_id':other,'origin':[0,0,0],'yaw':0};raw['grounds'][gid]={**raw['grounds'][source['ground_id']],'owner_id':other,'frame_id':frame};raw['regions'][region]={**raw['regions'][source['region_id']],'owner_id':other,'frame_id':frame,'ground_id':gid};raw['parcels'][b].update(owner_id=other,frame_id=frame,ground_id=gid,region_id=region)
        p=create(EnvironmentDocument(raw),c,ids);self.assertTrue(p['blocked']);self.assertTrue(any('소유자' in s for s in p['report']['reasons']))
    def test_both_sides_locks_unknowns_omission_and_exact_roundtrip(self):
        e,c,ids=fixture()
        for pid in ids[:2]:
            for flag in ('locked','detached','user_modified','overrides'):
                d=e.edited(lambda v:v['parcels'][pid].update({flag:True}));p=create(d,c,ids);self.assertTrue(p['blocked']);self.assertIn(pid,p['report']['reasons'][0])
        p=create(e,c,ids);d=p['environment'];fid=p['report']['fence_id'];d=d.edited(lambda v:(v['fences'][fid].update(future={'keep':[1,True]}),v['fences'][fid]['shared']['members'][1].update(future={'side':2})))
        q=edit(d,c,fid,height=1.3);self.assertFalse(q['blocked'],q['report']);self.assertEqual(d.data['fences'][fid]['future'],q['report']['after']['future']);self.assertEqual(d.data['fences'][fid]['shared'],q['report']['after']['shared']);self.assertEqual(q['environment'].dumps(),EnvironmentDocument.loads(q['environment'].dumps()).dumps())
        q=edit(d,c,fid,omitted=True);self.assertFalse(q['blocked'],q['report']);self.assertFalse(q['report']['parts']);self.assertEqual(fid,q['report']['after']['fence_id'])
        a,b=d.data['fences'][fid]['shared']['members'];q=propose(d,c,a['parcel_id'],1,b['parcel_id'],3,'REMOVE',fence_id=fid);self.assertTrue(q['blocked']);self.assertTrue(any('미지' in s for s in q['report']['reasons']))
    def test_protected_pads_access_plants_and_existing_fence_overlap_block(self):
        e,c,ids=fixture();p=ids[0];parcel=e.data['parcels'][p];sid=new_id('site');site={k:parcel[k] for k in ('ground_id','owner_id','frame_id')};site.update(parcel_id=p,polygon=[[-14,-4],[-9,-4],[-9,4],[-14,4]],height=0,blend=0)
        e=e.edited(lambda v:v['sites'].__setitem__(sid,site));q=create(e,c,ids);self.assertFalse(q['blocked'],q['report']);q=create(e,c,ids,inset=1.5);self.assertTrue(q['blocked']);self.assertTrue(any(sid in s for s in q['report']['reasons']))
        e,c,ids=fixture();q=independent(e,c,ids[0],'CREATE',omitted=True,sample=lambda q:0);self.assertFalse(q['blocked']);d=q['environment']
        for index in (0,2,3):
            q=independent(d,c,ids[0],'EDIT',edge=index,scope='EDGE',gate_kind='KEEP',sample=lambda q:0);self.assertFalse(q['blocked'],q['report']);d=q['environment']
        q=create(d,c,ids);self.assertFalse(q['blocked'],q['report']);q=create(d,c,ids,inset=.3);self.assertTrue(q['blocked']);self.assertTrue(any('기존 담장' in s for s in q['report']['reasons']))
    def test_topology_on_either_side_and_independent_fence_version_preservation(self):
        e,c,ids=fixture();q=create(e,c,ids);d=q['environment'];fid=q['report']['fence_id']
        for pid in ids[:2]:
            with self.assertRaisesRegex(ValueError,'공유 담장|참조'):d.edited(lambda v:v['parcels'].pop(pid))
            with self.assertRaisesRegex(ValueError,'공유 담장'):d.edited(lambda v:v['parcels'][pid]['polygon'][0].__setitem__(1,-11))
        old=d.to_dict();reordered={**old,'fences':dict(reversed(list(old['fences'].items())))};self.assertEqual(d.dumps(),EnvironmentDocument(reordered).dumps())
        q=independent(d,c,ids[2],'CREATE',omitted=True,sample=lambda q:0);self.assertFalse(q['blocked'],q['report']);self.assertEqual('1.11.0',q['environment'].data['version'])
    def test_plants_unknown_attachment_old_reader_and_order_preserved(self):
        from pathlib import Path
        from building_creator.core.values import digest
        e,c,ids=fixture();g=e.data['parcels'][ids[0]]['ground_id'];p=e.data['parcels'][ids[0]];rows={'TREE':[[-8,0,0,1,.2,2,'protected-tree']]}
        v={'ground_id':g,'owner_id':p['owner_id'],'frame_id':p['frame_id'],'seed':42,'resource_version':4,'layout_version':3,'frozen_points':rows,'layout_hash':digest(rows),'exclusions':[]}
        d=e.edited(lambda data:data['vegetation'].__setitem__(g,v));q=create(d,c,ids);self.assertTrue(q['blocked']);self.assertTrue(any('protected-tree' in x for x in q['report']['reasons']));self.assertEqual(d.dumps(),q['environment'].dumps())
        q=create(e,c,ids);d=q['environment'];fid=q['report']['fence_id'];d=d.edited(lambda data:data['fences'][fid].update(attachments={'future-id':{'locked':True}}));q=edit(d,c,fid);self.assertTrue(q['blocked']);self.assertTrue(any('future-id' in x for x in q['report']['reasons']))
        d=create(e,c,ids)['environment'];d=create(d,c,ids,1)['environment'];reordered=d.to_dict();reordered['fences']=dict(reversed(list(reordered['fences'].items())))
        a=EnvironmentGenerator().generate(d);b=EnvironmentGenerator().generate(EnvironmentDocument(reordered));self.assertEqual({x.component_id:x.hash for x in a.components},{x.component_id:x.hash for x in b.components})
        old=Path(__file__).resolve().parents[2]/'.local/environment-v1/installed-0.8.21-before-0.8.22/core/environment.py'
        namespace={'__name__':'legacy_environment_reader'};exec(compile(old.read_text(encoding='utf8'),str(old),'exec'),namespace);reader=namespace['EnvironmentDocument'].loads(d.dumps());self.assertTrue(reader.read_only);self.assertEqual(d.dumps(),reader.dumps())

    def test_older_independent_document_read_and_geometry_unchanged(self):
        from test_fences import fixture as old_fixture,create as old_create
        e,c,p,s=old_fixture();q=old_create(e,c,p,s);d=q['environment'];self.assertEqual('1.10.0',d.data['version']);self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps())
        self.assertEqual({x.component_id:x.hash for x in EnvironmentGenerator().generate(d).components},{x.component_id:x.hash for x in EnvironmentGenerator().generate(EnvironmentDocument.loads(d.dumps())).components})

if __name__=='__main__':unittest.main()
