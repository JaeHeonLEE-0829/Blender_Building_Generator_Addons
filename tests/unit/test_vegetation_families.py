"""Finite resource families, explicit selection and legacy appearance preservation."""
import math,unittest
from copy import deepcopy
from test_vegetation_edit import fixture_points
from building_creator.core.vegetation_catalog import entries,encode,decode,instance_index,variants,FAMILIES
from building_creator.core.vegetation import KEY,rows,config
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.values import digest
from building_creator.application.commands.vegetation import stroke
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.generators.vegetation import family_pack_dense as family_pack,environment_pack

class VegetationFamilyTests(unittest.TestCase):
    def apply(self,e,c,g,action='ADD',centers=None,**options):
        return stroke(e,c,g,EnvironmentGenerator().generate(e),centers or [[0,15,0]],action,{'scale_jitter':0,**options},lambda x,y:0)

    def test_exact_contract_catalog_and_legacy_indices(self):
        self.assertEqual(33,len(entries()));self.assertEqual(33,len(set(entries())))
        self.assertEqual({'TREE':3,'SHRUB':2,'GRASS':2,'ROCK':4},{k:len(v) for k,v in FAMILIES.items()})
        self.assertEqual(list(range(33)),[instance_index(k,encode(k,f,v)) for k,f,v in entries()])
        for k,f,v in entries():self.assertEqual((f,v),decode(k,encode(k,f,v)))
        for k in ('GRASS','ROCK','SHRUB','TREE'):
            for v in range(3):self.assertEqual(('GRASS','ROCK','SHRUB','TREE').index(k)*3+v,instance_index(k,v,4))
        for bad in (-1,7,99,True):
            with self.assertRaises(ValueError):variants('TREE',bad)

    def test_all_legacy_geometry_exact_and_66_real_family_variants(self):
        for expression in ('ANIME','REALISTIC'):
            hashes=set()
            for kind,family,variant in entries():
                with self.subTest(expression=expression,kind=kind,family=family,variant=variant):
                    mesh=family_pack.geometry(kind,expression,encode(kind,family,variant));self.assertTrue(mesh['faces']);self.assertTrue(mesh['vertices'])
                    self.assertTrue(all(len(p)==3 and all(math.isfinite(v) for v in p) for p in mesh['vertices']))
                    self.assertTrue(all(len(face)>=3 and all(0<=i<len(mesh['vertices']) for i in face) for face in mesh['faces']))
                    self.assertEqual(len(mesh['faces']),len(mesh['face_materials']))
                    for field in ('corner_uvs','corner_normals','smooth_faces'):
                        if field in mesh:self.assertEqual(len(mesh['faces']),len(mesh[field]),field)
                    hashes.add(digest([mesh['vertices'],mesh['faces']]))
                    if family==0:self.assertEqual(environment_pack.geometry(kind,expression,variant),mesh)
                    else:
                        radius={'TREE':2.5,'SHRUB':1.2,'GRASS':.8,'ROCK':1}[kind]
                        self.assertLessEqual(max(math.hypot(*p[:2]) for p in mesh['vertices']),radius)
            self.assertEqual(33,len(hashes))

    def test_assets_keep_existing_anchor_port_clearance_and_exact_size_contract(self):
        from building_creator.assets.vegetation_catalog import registry,resolve
        for expression in ('ANIME','REALISTIC'):
            self.assertEqual(33,len(registry(expression).all()))
            for kind,f,v in entries():
                asset,binding=resolve(kind,expression,f,v)
                self.assertEqual('EXACT',binding['binding_mode']);self.assertEqual(asset['content_hash'],binding['content_hash'])
                self.assertEqual([0,0,0],asset['anchors'][0]['transform']['position']);self.assertEqual([0,0,-1],asset['ports'][0]['direction'])
                self.assertEqual(asset['compatibility']['size_range']['min'],asset['compatibility']['size_range']['max'])
                self.assertEqual(digest(family_pack.geometry(kind,expression,encode(kind,f,v))),asset['extensions']['org.buildingcreator.vegetation_resource']['geometry_hash'])
                self.assertTrue(asset['clearance'])

    def test_explicit_family_upgrade_preserves_ids_unknown_tails_and_all_legacy_rows(self):
        e,c,g=fixture_points();d=e.to_dict();d['vegetation'][g]['frozen_points']['TREE'][0].extend([{'future':[17,31]}]);d['vegetation'][g]['layout_hash']=digest(d['vegetation'][g]['frozen_points']);e=EnvironmentDocument(d);raw=e.dumps()
        q=self.apply(e,c,g,kind='TREE',family=2,seed=718);s=q['environment'].data['vegetation'][g]
        self.assertEqual(6,s['resource_version']);self.assertEqual(4,s['resource_base']);self.assertEqual('1.3.0',s['extensions'][KEY]['version'])
        self.assertTrue(q['report']['added']);old={p[6]:(k,p) for k,p in rows(e.data['vegetation'][g])};new={p[6]:(k,p) for k,p in rows(s)}
        for key,value in old.items():self.assertEqual(value,new[key])
        self.assertTrue(all(6<=new[key][1][5]<9 for key in q['report']['added']))
        self.assertEqual(raw,e.dumps());self.assertEqual(q['environment'].dumps(),EnvironmentDocument.loads(q['environment'].dumps()).dumps())
        for key in ('grounds','roads','sites','parcels','frames','regions'):self.assertEqual(e.data[key],q['environment'].data[key])
        self.assertEqual(c.dumps(),q['city'].dumps())

    def test_family_and_point_draws_are_deterministic_without_entity_or_processing_order(self):
        e,c,g=fixture_points();a=self.apply(e,c,g,centers=[[-5,15,0],[5,15,0]],kind='ROCK',family=3,seed=97);b=self.apply(e,c,g,centers=[[5,15,0],[-5,15,0]],kind='ROCK',family=3,seed=97)
        self.assertEqual(a['environment'].data['vegetation'][g]['frozen_points'],b['environment'].data['vegetation'][g]['frozen_points'])

    def test_replace_uses_explicit_family_keeps_variation_and_point_tail(self):
        e,c,g=fixture_points();q=self.apply(e,c,g,'REPLACE',[[-10,0,0]],radius=1,kind='ROCK',family=3)
        p=q['environment'].data['vegetation'][g]['frozen_points']['ROCK'][0]
        self.assertEqual([-10,0,0,1.2,.3,11,'old-tree'],p)
        repeat=self.apply(q['environment'],c,g,'REPLACE',[[-10,0,0]],radius=1,kind='TREE',family=1)
        self.assertEqual(5,repeat['environment'].data['vegetation'][g]['frozen_points']['TREE'][-1][5])

    def test_pick_edit_then_remove_preserves_manual_and_lock_records(self):
        e,c,g=fixture_points();q=stroke(e,c,g,EnvironmentGenerator().generate(e),[[-10,0,0]],'EDIT',{'kind':'TREE','family':1,'variant':2,'scale':1.2},lambda x,y:0,entity_id='old-tree');e=q['environment']
        self.assertEqual(5,e.data['vegetation'][g]['frozen_points']['TREE'][0][5])
        r=self.apply(e,c,g,'REMOVE',[[-10,0,0]],radius=1)
        self.assertEqual(['old-tree'],r['report']['protected']);self.assertEqual(e.data['vegetation'][g]['frozen_points'],r['environment'].data['vegetation'][g]['frozen_points'])

    def test_legacy_read_does_not_upgrade_and_future_catalog_is_read_only(self):
        e,c,g=fixture_points();raw=e.dumps();self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps())
        e=self.apply(e,c,g,kind='TREE',family=1)['environment'];d=e.to_dict();d['vegetation'][g]['extensions'][KEY]['version']='9.0.0';self.assertTrue(EnvironmentDocument(d).read_only)
        d=e.to_dict();d['vegetation'][g]['resource_version']=7;self.assertTrue(EnvironmentDocument(d).read_only)
        d=e.to_dict();d['vegetation'][g]['frozen_points']['TREE'][0][5]=99;d['vegetation'][g]['layout_hash']=digest(d['vegetation'][g]['frozen_points'])
        with self.assertRaises(ValueError):EnvironmentDocument(d)

    def test_original_resource_palette_is_explicit_and_not_silently_replaced(self):
        e,c,g=fixture_points()
        for base in (2,3,4):
            old=e.edited(lambda d:d['vegetation'][g].update(resource_version=base));q=self.apply(old,c,g,kind='GRASS',family=1)
            self.assertEqual(base,q['environment'].data['vegetation'][g]['resource_base'])
        old=e.edited(lambda d:d['vegetation'][g].update(resource_version=1))
        with self.assertRaisesRegex(ValueError,'자원1'):self.apply(old,c,g,kind='GRASS',family=1)

    def test_published_resource5_assets_and_geometry_remain_exact(self):
        from pathlib import Path
        import json
        from building_creator.assets.vegetation_catalog import resolve
        old=json.loads((Path(__file__).resolve().parents[1]/'fixtures/vegetation-resource5-bindings.json').read_text(encoding='utf8'))
        for record in old['records']:
            family=next(i for i,f in enumerate(FAMILIES[record['kind']]) if f[0]==record['family'])
            _,binding=resolve(record['kind'],record['expression'],family,record['variant'],5)
            self.assertEqual(record['asset_binding'],binding)

    def test_explicit_edit_of_resource5_does_not_migrate_the_rest_of_population(self):
        e,c,g=fixture_points();new=self.apply(e,c,g,kind='TREE',family=1)['environment'];d=new.to_dict();d['vegetation'][g]['resource_version']=5;d['vegetation'][g]['extensions'][KEY]['version']='1.2.0';old=EnvironmentDocument(d);before=old.dumps()
        edited=self.apply(old,c,g,'REPLACE',centers=[[0,15,0]],kind='TREE',family=2)
        self.assertEqual(5,edited['environment'].data['vegetation'][g]['resource_version']);self.assertEqual('1.2.0',edited['environment'].data['vegetation'][g]['extensions'][KEY]['version']);self.assertEqual(before,old.dumps())

    def test_new_leaf_geometry_plane_agrees_with_surface_normal(self):
        for expression in ('ANIME','REALISTIC'):
            leaves=family_pack.Leaves(expression);leaves.add([0,0,1],[0,0,1],.3,.2,normal=[0,-1,0]);m=leaves.mesh
            self.assertGreater(max(v[2] for v in m['vertices'])-min(v[2] for v in m['vertices']),.25)
            self.assertLess(max(v[1] for v in m['vertices'])-min(v[1] for v in m['vertices']),.03)
            self.assertTrue(all(n==[0,-1,0] for face in m['corner_normals'] for n in face))

if __name__=='__main__':unittest.main()
