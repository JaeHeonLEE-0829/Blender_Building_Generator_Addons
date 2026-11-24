"""Coast shape kernel only. No Environment/UI activation claim."""
from copy import deepcopy
import math,unittest
from building_creator.core.coasts import validate,height,wave,coordinates
from building_creator.generators.coasts import geometry


def fixture():
    return {'coast_version':'1.0.0','shoreline':[[0.,-24.],[0.,24.]],'land_side':'LEFT',
            'level':1.25,'beach_width':7.,'beach_height':1.,'inland_slope':.08,
            'shallow_width':8.,'shallow_depth':2.,'offshore_width':14.,'offshore_depth':12.,
            'wave_amplitude':.35,'wave_length':9.,'wave_speed':1.1}


class CoastDevelopmentTests(unittest.TestCase):
    def test_document_plan_edit_and_old_reader_protection(self):
        from pathlib import Path
        import subprocess,sys
        from building_creator.generators.sea import sea
        from building_creator.generators.environment import EnvironmentGenerator
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.application.commands.coasts import edit
        e=sea(size=64);raw=e.dumps();cid=next(iter(e.data['coasts']))
        self.assertFalse(e.read_only);self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps())
        with self.assertRaisesRegex(ValueError,'최종 게이트'):EnvironmentGenerator(_development_regions=frozenset()).generate(e)
        g=EnvironmentGenerator();p=g.generate(e)
        self.assertEqual(1,len([c for c in p.components if c.geometry_value('coast_identity')]))
        changed=edit(e,cid,wave_amplitude=.4);q=g.generate(changed)
        self.assertEqual(0,g.metrics['terrain_generated'])
        self.assertEqual(set(p.by_id),set(q.by_id));self.assertNotEqual(p.hash,q.hash);self.assertEqual(raw,e.dumps())
        old=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.264.zip'
        code='import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s'
        result=subprocess.run([sys.executable,'-c',code,str(old)],input=raw,text=True,encoding='utf8',capture_output=True);self.assertEqual(0,result.returncode,result.stderr)
        future=e.to_dict();future['coasts'][cid]['coast_version']='9.0.0';self.assertTrue(EnvironmentDocument(future).read_only)

    def test_locked_scope_unknown_values_and_protected_use(self):
        from building_creator.generators.sea import sea
        from building_creator.application.commands.coasts import edit
        from building_creator.core.environment import EnvironmentDocument
        e=sea(size=64);cid=next(iter(e.data['coasts']));gid=e.data['coasts'][cid]['ground_id']
        e=e.edited(lambda d:d['coasts'][cid]['extensions'].update(future={'keep':[1,False]}));raw=e.dumps()
        changed=edit(e,cid,wave_speed=2);self.assertEqual(e.data['coasts'][cid]['extensions'],changed.data['coasts'][cid]['extensions']);self.assertEqual(raw,e.dumps())
        for category,key in [('coasts',cid),('grounds',gid),('regions',e.data['coasts'][cid]['region_id'])]:
            locked=e.edited(lambda d:d[category][key].update(locked=True))
            with self.assertRaisesRegex(ValueError,'잠금'):edit(locked,cid,level=.5)
        bad=e.to_dict();bad['coasts'][cid]['frame_id']='frame_missing'
        with self.assertRaises(ValueError):EnvironmentDocument(bad)

    def test_ground_and_water_contact_and_depth(self):
        r=fixture();validate(r,[-24,-24,24,24]);self.assertEqual(r['level'],height(r,0,12))
        self.assertAlmostEqual(r['level']+1,height(r,-7,0));self.assertAlmostEqual(r['level']-2,height(r,8,0));self.assertAlmostEqual(r['level']-12,height(r,22,0))
        for expression in ('ANIME','REALISTIC'):
            for t in (0,.3,1.,119/24):
                self.assertEqual(0,wave(r,0,4,t,expression))
                for x in (.001,.25,2,8,16,24):
                    value=wave(r,x,3,t,expression)
                    self.assertLessEqual(abs(value),r['wave_amplitude'])
                    self.assertGreaterEqual(r['level']+value,height(r,x,3))
        self.assertNotEqual(wave(r,9,3,.3,'ANIME'),wave(r,9,3,.3,'REALISTIC'))

    def test_actual_domain_partition_winding_UV_and_determinism(self):
        r=fixture();before=deepcopy(r);g=geometry(r,[-24,-24,24,24],'ANIME')
        self.assertEqual(g,geometry(r,[-24,-24,24,24],'ANIME'));self.assertEqual(before,r)
        self.assertEqual(set(g['face_materials']),{0,1,2})
        self.assertTrue(all(p[0]>=0 for p in g['vertices']))
        total=0.
        for face,material,uv in zip(g['faces'],g['face_materials'],g['uv_maps']['CoastCoord']):
            a,b,c=[g['vertices'][i] for i in face];area=((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))/2
            self.assertGreater(area,0)
            if material!=2:total+=area
            for index,coord in zip(face,uv):self.assertEqual([-coordinates(r,*g['vertices'][index][:2])[0],coordinates(r,*g['vertices'][index][:2])[1]],coord)
        self.assertAlmostEqual(24*48,total)
        self.assertGreater(len(geometry(r,[-24,-24,24,24],'REALISTIC')['vertices']),len(g['vertices']))

    def test_explicit_invalid_domain_and_depth_blocks(self):
        r=fixture()
        for field,value in [('wave_amplitude',1.),('offshore_depth',1.),('shallow_width',0.),('land_side','UNKNOWN'),('shoreline',[[0,0],[0,0]])]:
            candidate=deepcopy(r);candidate[field]=value
            with self.assertRaises(ValueError):validate(candidate,[-24,-24,24,24])
        with self.assertRaisesRegex(ValueError,'종점'):validate(r,[-24,-30,24,24])
        with self.assertRaisesRegex(ValueError,'육지와 바다'):validate(r,[1,-24,24,24])


if __name__=='__main__':unittest.main()
