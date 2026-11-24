import math
import unittest
from collections import Counter
from copy import deepcopy
from test_fence_topology import split_fixture
from building_creator.application.commands.parcels import edit
from building_creator.core.fence_seams import joins, distance, plane
from building_creator.core.fences import layout, offset_ring
from building_creator.core.environment import EnvironmentDocument
from building_creator.generators.fences import geometry
from building_creator.generators.geometry import box
from building_creator.generators.solid_clip import clipped


class FenceSeamTests(unittest.TestCase):
    def test_explicit_joint_edge_edit_preserves_ids_and_requires_both_parcels(self):
        from building_creator.application.commands.fence_seam_edit import propose
        from building_creator.core.fences import ordered_edges
        e,c,p,s,cut=split_fixture();d,_,_=edit(e,c,e.data['parcels'][p]['region_id'],p,'SPLIT',cut=cut,sample=lambda f,q:0)
        f=next(f for f in d.data['fences'].values() if joins(f)); j=next(iter(joins(f).values()))
        edge=next(i for i,(eid,_) in enumerate(ordered_edges(d.data['parcels'][f['parcel_id']],f)) if eid==j['edge_id'])
        ids=sorted({f['parcel_id'],d.data['fences'][j['other_fence_id']]['parcel_id']}); before=d.dumps()
        kwargs=dict(kit='WOOD',material='LIGHT',height=1.5,inset=.3,mode='FOLLOW',sample=lambda q:0)
        with self.assertRaisesRegex(ValueError,'모든 접합 필지'):propose(d,c,f['parcel_id'],edge,[f['parcel_id']],**kwargs)
        result=propose(d,c,f['parcel_id'],edge,ids,**kwargs);self.assertEqual(before,d.dumps())
        self.assertEqual(set(d.data['fences']),set(result['environment'].data['fences']))
        for fid,eid in result['report']['edge_pairs']:
            actual=result['environment'].data['fences'][fid]['edges'][eid]
            self.assertEqual(('WOOD',1.5),(actual['kit'],actual['height']))
        locked=d.edited(lambda x:x['parcels'][ids[1]].update(locked=True));raw=locked.dumps()
        with self.assertRaisesRegex(ValueError,'잠금'):propose(locked,c,f['parcel_id'],edge,ids,**kwargs)
        self.assertEqual(raw,locked.dumps())

    def test_joint_edit_keeps_compatible_user_asset_and_blocks_missing_part(self):
        from building_creator.application.commands.fence_seam_edit import propose
        from building_creator.application.commands.fence_asset_replace import propose as replace_asset
        from building_creator.core.fences import ordered_edges
        from building_creator.core.fence_assets import KEY
        from test_fence_asset_candidates import fixture as asset_fixture
        e,c,p,s,cut=split_fixture();d,_,_=edit(e,c,e.data['parcels'][p]['region_id'],p,'SPLIT',cut=cut,sample=lambda f,q:0)
        f=next(f for f in d.data['fences'].values() if joins(f));j=next(iter(joins(f).values()))
        edge=next(i for i,(eid,_) in enumerate(ordered_edges(d.data['parcels'][f['parcel_id']],f)) if eid==j['edge_id'])
        part=next(v for v in layout(d.data,f) if v['role']=='PANEL' and v['edge_id']!=j['edge_id'] and not v.get('boundary_clips'))
        copied,_=asset_fixture(part['length']); q=replace_asset(d,c,f['fence_id'],part['part_id'],copied);self.assertFalse(q['blocked'],q['report'])
        source=q['environment'];raw=source.dumps();ids=sorted({f['parcel_id'],source.data['fences'][j['other_fence_id']]['parcel_id']})
        result=propose(source,c,f['parcel_id'],edge,ids,kit='WOOD',material='LIGHT',height=1.5,inset=.3,mode='FOLLOW',sample=lambda q:0)
        self.assertEqual(raw,source.dumps());self.assertEqual(source.data['fences'][f['fence_id']]['extensions'][KEY],result['environment'].data['fences'][f['fence_id']]['extensions'][KEY])
        self.assertEqual(copied,result['environment'].data['fences'][f['fence_id']]['extensions'][KEY]['panels'][part['part_id']])
        from building_creator.generators.environment import EnvironmentGenerator
        self.assertTrue(any(v.geometry_value('fence_part')==part['part_id'] and v.geometry_value('boundary_asset_binding') for v in EnvironmentGenerator().generate(result['environment']).components))
        invalid=source.to_dict(); invalid['fences'][f['fence_id']]['extensions'][KEY]['panels']['missing_part']=invalid['fences'][f['fence_id']]['extensions'][KEY]['panels'].pop(part['part_id'])
        with self.assertRaises(ValueError):propose(EnvironmentDocument(invalid),c,f['parcel_id'],edge,ids,kit='WOOD',material='LIGHT',height=1.5,inset=.3,mode='FOLLOW',sample=lambda q:0)

    def test_clipped_boundary_asset_must_stay_wholly_on_its_own_side(self):
        from building_creator.application.commands.fence_asset_replace import propose
        from building_creator.core.fence_assets import KEY
        from building_creator.generators.environment import EnvironmentGenerator
        from test_fence_asset_candidates import fixture as asset_fixture
        import subprocess,sys
        from pathlib import Path
        e,c,p,s,cut=split_fixture();d,_,_=edit(e,c,e.data['parcels'][p]['region_id'],p,'SPLIT',cut=cut,sample=lambda f,q:0)
        f=next(f for f in d.data['fences'].values() if joins(f));parts=layout(d.data,f)
        part=next(v for v in parts if v['role']=='PANEL' and v.get('boundary_clips'))
        asset,_=asset_fixture(part['length']);before=d.dumps();q=propose(d,c,f['fence_id'],part['part_id'],asset)
        self.assertFalse(q['blocked'],q['report']);self.assertEqual(before,d.dumps())
        self.assertEqual('1.7.0',q['environment'].data['fences'][f['fence_id']]['extensions'][KEY]['version'])
        self.assertTrue(any(v.geometry_value('fence_part')==part['part_id'] and v.geometry_value('boundary_asset_binding') for v in EnvironmentGenerator().generate(q['environment']).components))
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.city import CityDocument
        bundle=capture(q['environment'],c,f['owner_id'],{})
        imported,_,_,_=merge(EnvironmentDocument(),CityDocument(),bundle,[150,0,0])
        values=[f['extensions'][KEY] for f in imported.data['fences'].values() if KEY in f.get('extensions',{})]
        self.assertEqual(1,len(values));self.assertEqual('1.7.0',values[0]['version']);self.assertEqual([asset],list(values[0]['panels'].values()))
        self.assertTrue(any(v.geometry_value('boundary_asset_binding') for v in EnvironmentGenerator().generate(imported).components))
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
        old=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.213.zip'
        run=subprocess.run([sys.executable,'-c',code,str(old)],input=q['environment'].dumps(),text=True,encoding='utf8',capture_output=True);self.assertEqual(0,run.returncode,run.stderr)
        end=next(v for v in parts if v['role']=='END' and v.get('seam_point_id'));crossing,_=asset_fixture(end['length'],'END')
        with self.assertRaisesRegex(ValueError,'함께 명시적으로'):propose(d,c,f['fence_id'],end['part_id'],crossing)
        self.assertEqual(before,d.dumps())

    def test_explicit_paired_asset_has_matching_caps_and_preserves_history(self):
        from building_creator.application.commands.fence_asset_replace import propose_pair
        from building_creator.core.fence_assets import KEY
        from building_creator.core.fence_asset_seams import pair
        from test_fence_asset_candidates import fixture as asset_fixture
        from building_creator.core.values import new_id
        from building_creator.application.commands.village_assets import record
        e,c,p,s,cut=split_fixture();d,_,_=edit(e,c,e.data['parcels'][p]['region_id'],p,'SPLIT',cut=cut,sample=lambda f,q:0)
        f=next(f for f in d.data['fences'].values() if joins(f));part=next(v for v in layout(d.data,f) if v.get('seam_point_id'))
        members=pair(d.data,f['fence_id'],part['part_id']);pids=[v['parcel_id'] for v,p in members];asset,_=asset_fixture(part['length'],'END');raw=d.dumps()
        with self.assertRaisesRegex(ValueError,'양쪽 필지'):propose_pair(d,c,f['fence_id'],part['part_id'],asset,confirmed_parcels=pids[:1])
        q=propose_pair(d,c,f['fence_id'],part['part_id'],asset,confirmed_parcels=pids);self.assertEqual(raw,d.dumps())
        import subprocess,sys
        from pathlib import Path
        old=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.217.zip'
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
        old_result=subprocess.run([sys.executable,'-c',code,str(old)],input=q['environment'].dumps(),text=True,encoding='utf8',capture_output=True);self.assertEqual(0,old_result.returncode,old_result.stderr)
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.city import CityDocument
        from building_creator.generators.environment import EnvironmentGenerator
        saved=capture(q['environment'],c,f['owner_id'],{})
        imported,_,_,_=merge(EnvironmentDocument(),CityDocument(),saved,[150,0,0])
        self.assertEqual(2,sum(v.get('extensions',{}).get(KEY,{}).get('version')=='1.9.0' for v in imported.data['fences'].values()))
        self.assertEqual(2,sum(bool(v.geometry_value('boundary_asset_binding')) for v in EnvironmentGenerator().generate(imported).components))
        different=d.to_dict()
        for values in different['fences'][members[1][0]['fence_id']]['samples'].values():values[:]=[z+.01 for z in values]
        with self.assertRaisesRegex(ValueError,'단면'):propose_pair(EnvironmentDocument(different),c,f['fence_id'],part['part_id'],asset,confirmed_parcels=pids)
        self.assertEqual(raw,d.dumps())
        tiny=d.to_dict()
        for item in tiny['fences'].values():
            for values in item['samples'].values():values[:]=[7.450580596923828e-09]*len(values)
        tiny=EnvironmentDocument(tiny)
        self.assertFalse(propose_pair(tiny,c,f['fence_id'],part['part_id'],asset,confirmed_parcels=pids)['blocked'])
        for fid,pid in [(f['fence_id'],p['part_id']) for f,p in members]:self.assertEqual(asset,q['environment'].data['fences'][fid]['extensions'][KEY]['panels'][pid])
        second=deepcopy(asset['asset']);second['asset_id']=new_id('ast');other=record(second,asset['realization'])
        again=propose_pair(q['environment'],c,f['fence_id'],part['part_id'],other,confirmed_parcels=pids)
        for a,b in members:self.assertEqual([asset],again['environment'].data['fences'][a['fence_id']]['extensions'][KEY]['history'][b['part_id']])
        locked=d.edited(lambda x:x['parcels'][pids[1]].update(locked=True))
        with self.assertRaisesRegex(ValueError,'잠금'):propose_pair(locked,c,f['fence_id'],part['part_id'],asset,confirmed_parcels=pids)
        from building_creator.application.commands.fence_seam_edit import propose as seam_edit
        from building_creator.core.fences import ordered_edges
        index=next(i for i,(eid,value) in enumerate(ordered_edges(q['environment'].data['parcels'][f['parcel_id']],q['environment'].data['fences'][f['fence_id']])) if eid==part['edge_id'])
        with self.assertRaisesRegex(ValueError,'실제 높이'):seam_edit(q['environment'],c,f['parcel_id'],index,pids,kit='WOOD',material='LIGHT',height=1.5,inset=.3,mode='FOLLOW',sample=lambda xy:0)

    def test_clipped_convex_box_is_closed_and_has_no_volume_on_other_side(self):
        for clip in ({'a':[0,-2],'b':[0,2],'sign':1}, {'a':[-2,-.75],'b':[2,.75],'sign':-1}):
            g=clipped(box((2,2,2)),clip)
            self.assertTrue(g['faces'])
            self.assertTrue(all(distance(clip,p)>=-1e-10 for p in g['vertices']))
            edges=Counter(tuple(sorted((a,b))) for f in g['faces'] for a,b in zip(f,f[1:]+f[:1]))
            self.assertTrue(all(n==2 for n in edges.values()),edges)
            volume=sum(sum(g['vertices'][f[0]][k]*[
                g['vertices'][f[i]][1]*g['vertices'][f[i+1]][2]-g['vertices'][f[i]][2]*g['vertices'][f[i+1]][1],
                g['vertices'][f[i]][2]*g['vertices'][f[i+1]][0]-g['vertices'][f[i]][0]*g['vertices'][f[i+1]][2],
                g['vertices'][f[i]][0]*g['vertices'][f[i+1]][1]-g['vertices'][f[i]][1]*g['vertices'][f[i+1]][0]][k] for k in range(3))/6 for f in g['faces'] for i in range(1,len(f)-1))
            self.assertAlmostEqual(4,volume,places=9)

    def test_cut_keeps_outer_fence_continuous_and_explicit_opposite_half_posts(self):
        e,c,p,s,cut=split_fixture();raw=e.dumps()
        d,_,report=edit(e,c,e.data['parcels'][p]['region_id'],p,'SPLIT',cut=cut,sample=lambda f,q:0)
        from building_creator.core.environment import latest_version
        self.assertEqual(raw,e.dumps());self.assertEqual(d.data['version'],latest_version(d.data['version'],'1.26.0'))
        self.assertEqual(2,len(report[0]['attachment_changes']['boundary_joins']))
        for fid,fence in d.data['fences'].items():
            for point_id,join in joins(fence).items():
                other=d.data['fences'][join['other_fence_id']];pp=d.data['parcels'][fence['parcel_id']];op=d.data['parcels'][other['parcel_id']]
                a=offset_ring(pp,fence)[0][pp['point_ids'].index(point_id)]
                b=offset_ring(op,other)[0][op['point_ids'].index(join['other_point_id'])]
                self.assertLess(math.dist(a,b),1e-7)
                self.assertAlmostEqual(cut[0][1],a[1],places=7)
                part=next(v for v in layout(d.data,fence) if v['role']=='END' and math.dist([(v['a'][i]+v['b'][i])/2 for i in (0,1)],a)<1e-7)
                g=geometry(part,fence['samples'][part['part_id']]);clip=plane(d.data,fence,point_id)
                self.assertTrue(all(distance(clip,q)>=-1e-9 for q in g['vertices']))
                self.assertTrue(any(abs(distance(clip,q))<1e-9 for q in g['vertices']))
        self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps())

    def test_one_sided_remove_and_broken_join_are_blocked_without_discarding_raw(self):
        from building_creator.application.commands.fences import propose
        e,c,p,s,cut=split_fixture();d,_,_=edit(e,c,e.data['parcels'][p]['region_id'],p,'SPLIT',cut=cut,sample=lambda f,q:0)
        before=d.dumps();f=next(iter(d.data['fences'].values()))
        with self.assertRaisesRegex(ValueError,'반대쪽'):propose(d,c,f['parcel_id'],'REMOVE')
        value=d.to_dict();del value['fences'][next(iter(joins(f).values()))['other_fence_id']]
        with self.assertRaises(ValueError):EnvironmentDocument(value)
        self.assertEqual(before,d.dumps())

    def test_slanted_cut_and_concave_or_clockwise_parcels_keep_join_contacts(self):
        from test_parcels import fixture
        from building_creator.application.commands.fences import propose
        shapes=[([[-24,-20],[0,-20],[-4,10],[-20,10]],[[-22, -5],[-2,-5]]),
                ([[-24,-20],[0,-20],[0,-10],[-6,-10],[-6,10],[-24,10]],[[-24,0],[-6,0]]),
                (list(reversed([[-24,-20],[0,-20],[0,10],[-24,10]])),[[-24,-2],[0,3]])]
        for polygon,cut in shapes:
            with self.subTest(polygon=polygon):
                e,c,r,g,v=fixture();e,c,rep=edit(e,c,r,None,'CREATE',kind='POLYGON',points=polygon);pid=rep[0]['parcel_id']
                q=propose(e,c,pid,'CREATE',sample=lambda q:0);self.assertFalse(q['blocked'],q['report'])
                d,_,_=edit(q['environment'],c,r,pid,'SPLIT',cut=cut,sample=lambda f,q:0)
                self.assertEqual(4,sum(len(joins(f)) for f in d.data['fences'].values()))
                EnvironmentDocument.loads(d.dumps())

    def test_both_sides_merge_again_but_one_sided_movement_stays_blocked(self):
        from building_creator.application.commands.parcel_translation import translate
        e,c,p,s,cut=split_fixture();d,_,_=edit(e,c,e.data['parcels'][p]['region_id'],p,'SPLIT',cut=cut,sample=lambda f,q:0)
        before=d.dumps();f=next(iter(d.data['fences'].values()))
        result=translate(d,c,[f['parcel_id']],[.375,0],{})
        self.assertTrue(result['blocked']);self.assertTrue(any('반대쪽' in v for v in result['report']['reasons']),result['report'])
        ids=list(d.data['parcels']);merged,_,_=edit(d,c,d.data['parcels'][ids[0]]['region_id'],ids[0],'MERGE',merge_id=ids[1],sample=lambda f,q:0)
        self.assertFalse(any(joins(f) for f in merged.data['fences'].values()))
        self.assertEqual(before,d.dumps())

    def test_join_unknown_attachment_or_lock_is_not_discarded_by_merge(self):
        e,c,p,s,cut=split_fixture();d,_,_=edit(e,c,e.data['parcels'][p]['region_id'],p,'SPLIT',cut=cut,sample=lambda f,q:0)
        ids=list(d.data['parcels']);f=next(f for f in d.data['fences'].values() if joins(f));point_id=next(iter(joins(f)))
        for field,value in (('locked',True),('future',{'keep':[1,False]})):
            source=d.edited(lambda v:joins(v['fences'][f['fence_id']])[point_id].update({field:value}));before=source.dumps()
            with self.assertRaisesRegex(ValueError,'미지'):edit(source,c,source.data['parcels'][ids[0]]['region_id'],ids[0],'MERGE',merge_id=ids[1],sample=lambda f,q:0)
            self.assertEqual(before,source.dumps())

    def test_sloping_ground_both_half_posts_share_exact_measured_vertical_envelope(self):
        from test_parcels import fixture
        from building_creator.application.commands.fences import propose
        from building_creator.generators.environment import raw_height,EnvironmentGenerator
        for slope,mode in (([.03,.04],'FOLLOW'), ([-.03,.04],'STEP')):
            with self.subTest(slope=slope,mode=mode):
                e,c,r,g,v=fixture();e=e.edited(lambda d:d['grounds'][g].update(slope=slope))
                e,c,rep=edit(e,c,r,None,'CREATE',kind='POLYGON',points=[[-24,-20],[0,-20],[0,10],[-24,10]]);pid=rep[0]['parcel_id']
                sample=lambda q:raw_height(e.data['grounds'][g],*q)
                q=propose(e,c,pid,'CREATE',mode=mode,sample=sample);self.assertFalse(q['blocked'],q['report'])
                d,_,_=edit(q['environment'],c,r,pid,'SPLIT',cut=[[-24,.375],[0,.375]],sample=lambda f,q:sample(q));before=d.dumps();caps={}
                for fid,f in d.data['fences'].items():
                    for part in layout(d.data,f):
                        if 'seam_point_id' not in part:continue
                        key=part['seam_point_id'];mesh=geometry(part,f['samples'][part['part_id']]);clip=plane(d.data,f,key)
                        z=[q[2] for q in mesh['vertices'] if abs(distance(clip,q))<1e-9]
                        caps[fid,key]=[min(z),max(z)]
                        self.assertIsNotNone(part['support_envelope'])
                self.assertEqual(4,len(caps))
                for fid,f in d.data['fences'].items():
                    for key,j in joins(f).items():
                        for a,b in zip(caps[fid,key],caps[j['other_fence_id'],j['other_point_id']]):self.assertAlmostEqual(a,b,places=12)
                EnvironmentGenerator().generate(d)
                self.assertEqual(before,d.dumps(), 'Envelope derivation must remain observational')
