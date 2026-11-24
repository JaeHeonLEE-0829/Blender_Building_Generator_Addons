import unittest,math
from copy import deepcopy
from building_creator.generators.environment import hillside,EnvironmentGenerator,road_mesh
from building_creator.application.commands.village import group_existing,capture,merge
from building_creator.application.commands.road_junctions import propose
from building_creator.core.city import CityDocument
from building_creator.core.values import new_id
from building_creator.core.roads import identities
from building_creator.core.road_junctions import project,geometry,shape,surface_road
from building_creator.core.regions import area,overlap

def fixture(kind='T'):
    e=hillside(size=64,road=False);g=next(iter(e.data['grounds']));e=e.edited(lambda d:(d['vegetation'].clear(),d['grounds'][g].update(slope=[0,0],amplitude=0)))
    e,c,v=group_existing(e,CityDocument(),'Junction',pivot=[0,0,0]);reg=next(iter(e.data['regions']));ids=[new_id('road') for _ in range(2)]
    pts=[[[-24,0,.06],[24,0,.06]],[[0,4 if kind=='T' else -24,.06],[0,24,.06]]]
    e=e.edited(lambda d:[d['roads'].__setitem__(rid,{'points':p,'ground_id':g,'owner_id':v,'frame_id':d['grounds'][g]['frame_id'],'width':4,'sidewalk':1,'surface_version':3,'future':{'keep':[1,2]}}) for rid,p in zip(ids,pts)])
    args=dict(kind=kind,road_a=ids[0],road_b=ids[1],segment_a=identities(e.data['roads'][ids[0]],ids[0])[1][0],segment_b=identities(e.data['roads'][ids[1]],ids[1])[1][0],point_b=identities(e.data['roads'][ids[1]],ids[1])[0][0],region_id=reg,height=.06)
    return e,c,args

class JunctionTests(unittest.TestCase):
    def test_t_cross_planar_patch_no_top_overlap_and_retained_identity(self):
        for kind in ('T','CROSS'):
            e,c,args=fixture(kind);before=e.dumps();p=propose(e,c,**args);self.assertFalse(p['blocked'],p['report']);d=p['environment'].data;j=p['report']['after_junction'];roads=project(d)
            meshes=[road_mesh(roads[m['road_id']]) for m in j['members']]+[geometry(d,j)];tops=[]
            for mesh in meshes:
                for face,role in zip(mesh['faces'],mesh['face_materials']):
                    if mesh['materials'][role] not in ('asphalt','sidewalk'):continue
                    poly=[mesh['vertices'][i][:2] for i in face]
                    if abs(area(poly))>1e-9:tops.append(poly)
            self.assertTrue(tops)
            # Inclusive polygon clipping must not retain vertical curb faces
            # on the patch boundary: these would visibly close the road gates.
            mask=shape(d,j)[4]
            for mesh in meshes[:-1]:
                for face in mesh['faces']:
                    points=[mesh['vertices'][i] for i in face]
                    covered=all((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])>=-1e-9
                                for p in points for a,b in zip(mask,mask[1:]+mask[:1]))
                    self.assertFalse(covered)
                    from building_creator.core.road_junctions import clip3
                    inside=points
                    for a,b in zip(mask,mask[1:]+mask[:1]):inside=clip3(inside,a,b)
                    for k in range(1,len(inside)-1):
                        u=[inside[k][n]-inside[0][n] for n in range(3)]
                        v=[inside[k+1][n]-inside[0][n] for n in range(3)]
                        self.assertLess(sum((u[(n+1)%3]*v[(n+2)%3]-u[(n+2)%3]*v[(n+1)%3])**2 for n in range(3)),1e-15)
            for i,a in enumerate(tops):
                for b in tops[i+1:]:self.assertLess(overlap(a,b),1e-7)
            from building_creator.core.environment import road_strips
            strips=[list(road_strips(d['roads'][m['road_id']])) for m in j['members']]
            expected=sum(abs(area(s)) for group in strips for s in group)-sum(overlap(a,b) for a in strips[0] for b in strips[1])
            self.assertAlmostEqual(expected,sum(abs(area(poly)) for poly in tops),places=7)
            for rid,r in d['roads'].items():self.assertEqual(identities(e.data['roads'][rid],rid),identities(r,rid));self.assertEqual(r['future'],{'keep':[1,2]})
            self.assertEqual(before,e.dumps());self.assertEqual(c.dumps(),p['city'].dumps())
            plan=EnvironmentGenerator().generate(p['environment']);self.assertEqual(1,sum(x.component['semantic'].startswith('junction:') for x in plan.components))
    def test_edit_stable_ids_grade_and_unknown_fields(self):
        e,c,args=fixture('CROSS');p=propose(e,c,**args);e=p['environment'];jid=p['report']['junction_id'];e=e.edited(lambda d:d['road_junctions'][jid].update(future={'keep':True}))
        q=propose(e,c,junction_id=jid,height=.3,width_a=5,walk_a=.5,width_b=6,walk_b=1)
        self.assertFalse(q['blocked'],q['report']);self.assertEqual(jid,q['report']['junction_id']);self.assertEqual({'keep':True},q['environment'].data['road_junctions'][jid]['future'])
        for rid,r in project(q['environment'].data).items():
            p=surface_road(r)['points'];self.assertEqual([.3,.3],[v[2] for v in p[1:-1]])
            self.assertEqual(e.data['roads'][rid]['point_ids'],r['point_ids'])
    def test_unsupported_geometry_and_duplicate_block(self):
        e,c,a=fixture('CROSS');p=propose(e,c,**a);q=propose(p['environment'],c,**a);self.assertTrue(q['blocked']);self.assertIn('중복',' '.join(q['report']['reasons']))
        for change in (lambda d:d['roads'][a['road_b']]['points'][1].__setitem__(0,2),lambda d:d['roads'][a['road_a']].update(width=50)):
            bad=e.edited(change);q=propose(bad,c,**a);self.assertTrue(q['blocked'])
        q=propose(e,c,**{**a,'height':10});self.assertTrue(q['blocked']);self.assertIn('10%',' '.join(q['report']['reasons']))
    def test_locks_owner_direct_edits_and_broken_selection_block(self):
        e,c,a=fixture()
        for flag in ('locked','detached','user_modified','overrides'):
            bad=e.edited(lambda d:d['roads'][a['road_a']].update({flag:True}))
            with self.assertRaisesRegex(ValueError,'잠금'):propose(bad,c,**a)
        with self.assertRaisesRegex(ValueError,'명시'):propose(e,c,**{**a,'segment_a':'missing'})
    def test_frontage_safe_far_reference_and_near_access_block(self):
        from building_creator.application.commands.road_frontage import propose as front
        from building_creator.core.road_frontage import KEY,resolve
        for offset,blocked in ((1,False),(20,True)):
            e,c,a=fixture();e,c,reports=front(e,c,a['region_id'],a['road_a'],offset=offset,width=6,depth=8,setback=1,side='RIGHT')
            self.assertFalse(reports[0]['reasons']);p=propose(e,c,**a);self.assertEqual(blocked,p['blocked'],p['report'])
            if not blocked:
                parcel=p['environment'].data['parcels'][reports[0]['parcel_id']];self.assertEqual(0,resolve(p['environment'].data['roads'][a['road_a']],parcel['extensions'][KEY]))
    def test_village_independence_frame_and_read_only_compatibility(self):
        e,c,a=fixture('CROSS');p=propose(e,c,**a);e=p['environment'];v=next(iter(e.data['villages']));preset=capture(e,c,v,{});incoming,city,_,v2=merge(e,c,preset,[100,0,2],.4,validate=False)
        junctions=incoming.data['road_junctions'];self.assertEqual(2,len(junctions));self.assertEqual({v,v2},{j['owner_id'] for j in junctions.values()});self.assertEqual(2,len({m['road_id'] for j in junctions.values() for m in j['members'] if m is j['members'][0]}))
        self.assertFalse(incoming.read_only);self.assertEqual(incoming.dumps(),type(e).loads(incoming.dumps()).dumps())
    def test_existing_road_edit_requires_joint_edit_and_no_input_mutation(self):
        from building_creator.application.commands.roads import propose as edit
        e,c,a=fixture();p=propose(e,c,**a);e=p['environment'];before=e.dumps()
        with self.assertRaisesRegex(ValueError,'교차로'):edit(e,c,a['road_a'],a['region_id'],'DIMENSIONS',width=5,sidewalk=.5)
        self.assertEqual(before,e.dumps())

    def test_float32_read_preserves_authored_height_and_version_after_brush(self):
        import struct
        from building_creator.application.commands.vegetation import prepare
        e,c,a=fixture();a['height']=struct.unpack('f',struct.pack('f',.06))[0];p=propose(e,c,**a);self.assertFalse(p['blocked']);self.assertEqual(.06,p['report']['after_junction']['center'][2])
        e=p['environment'];g=next(iter(e.data['grounds']));after,_=prepare(e,c,g,EnvironmentGenerator().generate(e));self.assertEqual('1.9.0',after.data['version']);self.assertEqual(e.data['road_junctions'],after.data['road_junctions'])

if __name__=='__main__':unittest.main()
