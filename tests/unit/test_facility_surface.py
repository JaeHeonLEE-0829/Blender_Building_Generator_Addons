from copy import deepcopy
import math
import unittest
from test_facilities import fixture
from building_creator.core.values import new_id
from building_creator.core.roads import promote
from building_creator.core.facility_surface import bind,resolve
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument
from building_creator.application.commands.facilities import propose
from building_creator.application.commands.village import capture,merge
from building_creator.generators.environment import EnvironmentGenerator,road_mesh


def road_fixture(walk=4):
    e,c,v,r=fixture();rid=new_id('road');region=e.data['regions'][r];road={k:region[k] for k in ('ground_id','owner_id','frame_id')};road.update(points=[[-40,0,0],[40,0,0]],width=4,sidewalk=walk,blend=1)
    promote(road,rid,r);e=e.edited(lambda d:(d.update(version='1.17.0'),d['roads'].__setitem__(rid,road)))
    return e,c,v,r,rid


def binding(e,r,rid,station=20,**kw):
    return bind(e.data,e.data['regions'][r],rid,e.data['roads'][rid]['segment_ids'][0],side=kw.pop('side','LEFT'),station=station,inset=kw.pop('inset',2),facing=kw.pop('facing','TOWARD_ROAD'),**kw)


def create(e,c,r,rid,kind='BENCH',station=20,**kw):
    b=binding(e,r,rid,station,**kw);g=road_mesh(e.data['roads'][rid]);triangles=[[g['vertices'][i] for i in f] for f,index in zip(g['faces'],g['face_materials']) if g['materials'][index]=='sidewalk']
    return propose(e,c,r,'CREATE',kind=kind,surface_binding=b,surface_triangles=triangles)


class FacilitySurfaceTests(unittest.TestCase):
    def test_explicit_support_and_identity_without_road_or_terrain_regeneration(self):
        e,c,v,r,rid=road_fixture();before=e.dumps();old=EnvironmentGenerator().generate(e);q=create(e,c,r,rid);self.assertFalse(q['blocked'],q['report']['reasons']);fid=q['report']['facility_id'];f=q['environment'].data['facilities'][fid];self.assertAlmostEqual(.18,f['position'][2]);self.assertEqual([-20.,4.],f['position'][:2]);self.assertEqual(before,e.dumps());self.assertEqual(c.dumps(),q['city'].dumps())
        new=EnvironmentGenerator().generate(q['environment'])
        for cid,entry in old.by_id.items():self.assertEqual(entry.payload['geometry'],new.by_id[cid].payload['geometry'])
        self.assertEqual(q['environment'].dumps(),EnvironmentDocument.loads(q['environment'].dumps()).dumps());self.assertEqual(fid,q['report']['after']['facility_id'])

    def test_broken_reference_and_host_width_grade_or_segment_change_block_with_ids(self):
        e,c,v,r,rid=road_fixture();q=create(e,c,r,rid);e=q['environment'];fid=q['report']['facility_id'];sid=e.data['roads'][rid]['segment_ids'][0]
        for change in (lambda d:d['roads'][rid].update(width=4.2),lambda d:d['roads'][rid].update(sidewalk=4.2),lambda d:d['roads'][rid]['points'][0].__setitem__(2,.1),lambda d:d['roads'][rid]['segment_ids'].__setitem__(0,new_id('rdseg'))):
            with self.assertRaisesRegex(ValueError,rid):e.edited(change)
        with self.assertRaisesRegex(ValueError,'참조'):bind(e.data,e.data['regions'][r],rid+'-missing',sid,side='LEFT',station=20,inset=2,facing='TOWARD_ROAD')
        self.assertEqual(sid,e.data['facilities'][fid]['surface_binding']['segment_id'])

    def test_fixed_body_and_service_space_must_fit_selected_sidewalk(self):
        e,c,v,r,rid=road_fixture(1);b=binding(e,r,rid,inset=.5);q=propose(e,c,r,'CREATE',kind='VENDING_DRINK',surface_binding=b,surface_triangles=[]);self.assertTrue(q['blocked']);self.assertIn('축소',' '.join(q['report']['reasons']));self.assertEqual(e.dumps(),q['environment'].dumps())
        e,c,v,r,rid=road_fixture();q=create(e,c,r,rid,station=.1);self.assertTrue(q['blocked']);self.assertIn('보도 구간 밖',' '.join(q['report']['reasons']))
        right=binding(e,r,rid,side='RIGHT',facing='TOWARD_ROAD');p,yaw,_=resolve(e.data,right);self.assertEqual([-20.,-4.,0],p);self.assertAlmostEqual(math.pi,yaw)

    def test_opaque_nested_surface_payload_is_preserved_and_never_deleted_or_rebound(self):
        e,c,v,r,rid=road_fixture();q=create(e,c,r,rid);e=q['environment'];fid=q['report']['facility_id'];e=e.edited(lambda d:d['facilities'][fid]['surface_binding'].update(future_surface={'keep':[1,2]}));f=e.data['facilities'][fid];b=binding(e,r,rid,previous=f['surface_binding']);self.assertEqual(f['surface_binding'],b)
        for action in ('REMOVE','MOVE'):
            if action=='REMOVE':
                with self.assertRaisesRegex(ValueError,'미지'):propose(e,c,r,action,facility_id=fid)
            else:
                q=propose(e,c,r,action,facility_id=fid,surface_binding={},position=[20,30]);self.assertTrue(q['blocked']);self.assertIn('미지',' '.join(q['report']['reasons']))
        with self.assertRaisesRegex(ValueError,'미지'):binding(e,r,rid,station=21,previous=f['surface_binding'])

    def test_import_forks_host_identity_but_keeps_asset_and_opaque_payload(self):
        e,c,v,r,rid=road_fixture();q=create(e,c,r,rid);e=q['environment'];fid=q['report']['facility_id'];asset=e.data['facilities'][fid]['asset_binding'];e=e.edited(lambda d:d['facilities'][fid]['surface_binding'].update(opaque={'source_id':rid}));bundle=capture(e,c,v,{})
        a,ac,bps,va=merge(EnvironmentDocument(),CityDocument(),bundle,[0,0,0]);b,bc,bps,vb=merge(a,ac,bundle,[200,0,0]);fac=list(b.data['facilities'].values());self.assertEqual(2,len(fac));self.assertNotEqual(fac[0]['surface_binding']['road_id'],fac[1]['surface_binding']['road_id'])
        for f in fac:
            resolve(b.data,f['surface_binding'],f);self.assertEqual(asset,f['asset_binding']);self.assertEqual({'source_id':rid},f['surface_binding']['opaque'])

    def test_future_surface_version_is_read_only_without_promoting_old_documents(self):
        e,c,v,r,rid=road_fixture();q=create(e,c,r,rid);d=q['environment'].to_dict();next(iter(d['facilities'].values()))['surface_binding']['version']='99.0.0';future=EnvironmentDocument(d);self.assertTrue(future.read_only);self.assertEqual(d,future.to_dict())
        old=fixture()[0];raw=old.dumps();self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps());self.assertEqual(old.data['version'],EnvironmentDocument.loads(raw).data['version'])
