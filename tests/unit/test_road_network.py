import unittest,math
from copy import deepcopy
from building_creator.generators.environment import hillside,EnvironmentGenerator,road_mesh
from building_creator.application.commands.village import group_existing,capture,merge
from building_creator.application.commands.road_junctions import propose
from building_creator.core.city import CityDocument
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.values import new_id
from building_creator.core.roads import identities,support
from building_creator.core.road_junctions import project,surface_road,shape,clip3

def fixture(split=False):
    e=hillside(size=128,road=False);g=next(iter(e.data['grounds']))
    e=e.edited(lambda d:(d['vegetation'].clear(),d['grounds'][g].update(slope=[0,0],amplitude=0)))
    e,c,v=group_existing(e,CityDocument(),'Road network',pivot=[0,0,0]);reg=next(iter(e.data['regions']))
    paths=[[[-52,0,.06],[52,0,.06]],[[0,-26,.06],[0,26,.06]],[[-28,4,.06],[-28,26,.06]],[[28,4,.06],[28,26,.06]]]
    if split:paths[0].insert(1,[14,0,.06])
    ids=[new_id('road') for _ in paths]
    e=e.edited(lambda d:[d['roads'].__setitem__(rid,dict(name=name,points=p,width=4,sidewalk=1,surface_version=3,ground_id=g,owner_id=v,frame_id=d['grounds'][g]['frame_id'],future={'keep':[1,2]})) for rid,p,name in zip(ids,paths,['Main','Cross','T West','T East'])])
    def args(n):
        a,b=ids[0],ids[n];i=1 if split and n==3 else 0
        return dict(kind='CROSS' if n==1 else 'T',road_a=a,road_b=b,segment_a=identities(e.data['roads'][a],a)[1][i],segment_b=identities(e.data['roads'][b],b)[1][0],point_b=identities(e.data['roads'][b],b)[0][0],region_id=reg,height=.06)
    return e,c,ids,[args(n) for n in (1,2,3)]

def connected(split=False):
    e,c,ids,args=fixture(split);js=[]
    for a in args:
        p=propose(e,c,**a)
        if p['blocked']:raise AssertionError(p['report'])
        e=p['environment'];js.append(p['report']['junction_id'])
    return e,c,ids,js,args

class RoadNetworkTests(unittest.TestCase):
    def test_same_and_different_segments_stable_ids_and_all_affected(self):
        for split in (False,True):
            original,c,ids,args=fixture(split);e=original;js=[]
            for a in args:
                p=propose(e,c,**a);self.assertFalse(p['blocked'],p['report']);e=p['environment'];js.append(p['report']['junction_id'])
            self.assertEqual('1.9.0',e.data['version']);self.assertEqual(3,len(e.data['road_junctions']))
            for rid in ids:self.assertEqual(identities(original.data['roads'][rid],rid),identities(e.data['roads'][rid],rid))
            p=propose(e,c,junction_id=js[1],height=.26,width_a=5,walk_a=.5)
            self.assertFalse(p['blocked'],p['report']);self.assertEqual(set(js),set(p['report']['junction_ids']));self.assertEqual(set(ids),set(p['report']['road_ids']))
            self.assertEqual(set(js),set(p['environment'].data['road_junctions']))
            for j in (js[0],js[2]):self.assertEqual(e.data['road_junctions'][j],p['environment'].data['road_junctions'][j])

    def test_junction_iteration_order_and_ids_do_not_choose_geometry_or_height(self):
        e,c,ids,js,_=connected();e=propose(e,c,junction_id=js[1],height=.36)['environment']
        d=e.to_dict();d['road_junctions']=dict(reversed(list(d['road_junctions'].items())))
        a=project(e.data);b=project(d)
        for rid in ids:self.assertEqual(road_mesh(a[rid]),road_mesh(b[rid]))
        first=EnvironmentGenerator().generate(e);other=EnvironmentGenerator().generate(EnvironmentDocument(d))
        self.assertEqual({x.component['semantic']:x.hash for x in first.components},{x.component['semantic']:x.hash for x in other.components})
        d=e.to_dict();d['road_junctions']={new_id('rjct'):v for _,v in reversed(list(d['road_junctions'].items()))}
        for rid in ids:self.assertEqual(road_mesh(a[rid]),road_mesh(project(d)[rid]))

    def test_all_native_geometry_gates_open_and_between_junction_grade_interpolated(self):
        e,c,ids,js,_=connected();e=propose(e,c,junction_id=js[1],height=.46)['environment'];roads=project(e.data)
        self.assertAlmostEqual(.26,support(roads[ids[0]],-14,0)[1])
        for j in e.data['road_junctions'].values():
            mask=shape(e.data,j)[4]
            for m in j['members']:
                mesh=road_mesh(roads[m['road_id']])
                for f in mesh['faces']:
                    inside=[mesh['vertices'][i] for i in f]
                    for a,b in zip(mask,mask[1:]+mask[:1]):inside=clip3(inside,a,b)
                    for i in range(1,len(inside)-1):
                        u=[inside[i][k]-inside[0][k] for k in range(3)];v=[inside[i+1][k]-inside[0][k] for k in range(3)]
                        self.assertLess(sum((u[(k+1)%3]*v[(k+2)%3]-u[(k+2)%3]*v[(k+1)%3])**2 for k in range(3)),1e-14)

    def test_duplicate_close_width_and_neighbor_height_fail_without_mutating_inputs(self):
        e,c,ids,js,args=connected();raw=e.dumps()
        for kwargs in (dict(junction_id=js[0],height=5),dict(junction_id=js[0],height=.06,width_b=31,walk_b=5),args[1]):
            p=propose(e,c,**kwargs);self.assertTrue(p['blocked'],p['report']);self.assertTrue(p['report']['reasons']);self.assertEqual(raw,e.dumps())
        # A fourth branch too close to the west T must report the neighboring IDs.
        for x in (-24,-21.5):  # Overlap, then disjoint patches with only 0.5m clear approach.
            rid=new_id('road');d=e.to_dict();template=deepcopy(d['roads'][ids[2]])
            for k in ('point_ids','segment_ids','extensions'):template.pop(k,None)
            template['points']=[[x,4,.06],[x,26,.06]];d['roads'][rid]=template;bad=EnvironmentDocument(d)
            p=propose(bad,c,**{**args[1],'road_b':rid,'segment_b':identities(template,rid)[1][0],'point_b':identities(template,rid)[0][0]})
            self.assertTrue(p['blocked']);self.assertIn(js[1],' '.join(p['report']['reasons']))

    def test_network_locks_unknown_data_frontage_protection_and_village_independence(self):
        e,c,ids,js,args=connected();d=e.to_dict();d['road_junctions'][js[2]]['future']={'keep':[9]};e=EnvironmentDocument(d)
        q=propose(e,c,junction_id=js[0],height=.06,width_a=5,walk_a=.5);self.assertFalse(q['blocked'],q['report']);self.assertEqual({'keep':[9]},q['environment'].data['road_junctions'][js[2]]['future'])
        d=e.to_dict();d['road_junctions'][js[2]]['locked']=True
        p=propose(EnvironmentDocument(d),c,junction_id=js[0],height=.06,width_a=5);self.assertTrue(p['blocked']);self.assertIn(js[2],' '.join(p['report']['reasons']))
        v=next(iter(e.data['villages']));out,city,_,v2=merge(e,c,capture(e,c,v,{}),[160,0,2],.3,validate=False)
        self.assertEqual(6,len(out.data['road_junctions']));self.assertEqual({v,v2},{j['owner_id'] for j in out.data['road_junctions'].values()})
        self.assertEqual(out.dumps(),EnvironmentDocument.loads(out.dumps()).dumps())

    def test_neighbor_grade_and_frontage_protected_height_are_not_overwritten(self):
        from building_creator.application.commands.road_frontage import propose as frontage
        e,c,ids,js,_=connected()
        # 2.3m is below the branch endpoint's grade limit, but exceeds the
        # 22m clear run to both adjacent junctions. The neighboring IDs matter.
        p=propose(e,c,junction_id=js[0],height=2.3)
        self.assertTrue(p['blocked']);self.assertTrue(any(js[0] in r and (js[1] in r or js[2] in r) for r in p['report']['reasons']))
        e,c,rows=frontage(e,c,next(iter(e.data['regions'])),ids[0],offset=1,width=6,depth=8,setback=1,side='RIGHT')
        self.assertFalse(rows[0]['reasons']);pid=rows[0]['parcel_id']
        q=propose(e,c,junction_id=js[0],height=.06,width_a=5,walk_a=.5)
        self.assertFalse(q['blocked'],q['report']);self.assertIn(pid,{r.get('parcel_id') for r in q['report']['references']})
        p=propose(e,c,junction_id=js[1],height=.26)
        self.assertTrue(p['blocked']);self.assertTrue(any(pid in r and '높이' in r for r in p['report']['reasons']))

if __name__=='__main__':unittest.main()
