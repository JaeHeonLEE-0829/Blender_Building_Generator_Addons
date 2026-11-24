"""Village imports share only kit layout work; the resulting physical plans remain independent."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from building_creator.application.commands.environment import connect_placement
from building_creator.application.commands.village import capture, group_existing, merge
from building_creator.application.services.building import BuildingService
from building_creator.application.services.cache import PlanCache
from building_creator.application.services.disk_cache import ManagedCache
from building_creator.core.city import CityDocument, placement
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.values import new_id
from building_creator.generators.environment import hillside
from building_creator.profiles import kit_assembly
from building_creator.profiles.authoring import create_blueprint


class VillageKitReuseTests(unittest.TestCase):
    @staticmethod
    def source_preset():
        bp=create_blueprint('HOUSE',parameters={'building.style':'TOKYO_SHOWA','vegetation.count':0})
        opaque={'foreign_owner':'unchanged','nested':[None,17]}
        def keep(document):
            document['extensions']['example.future']=opaque
            part=next(iter(document['components'].values()))
            part['extensions']['example.future']=opaque
        bp=bp.edited(keep)
        env=hillside(size=64,origin=(13,7,2))
        city=CityDocument()
        pid=new_id('plc')
        def fill(d):
            d['designs'][bp.building_id]=dict(design_id=bp.building_id,name='Sample',extensions={})
            d['placements'][pid]=placement(bp.building_id,(13,22,3),placement_id=pid)
        city=city.edited(fill)
        env,city=connect_placement(env,city,pid,{'width':8,'depth':6},next(iter(env.data['grounds'])))
        env,city,vid=group_existing(env,city,'Kit import',pivot=[0,0,0])
        return capture(env,city,vid,{bp.building_id:bp})

    def test_two_real_imports_match_their_own_uncached_plans(self):
        preset=self.source_preset()
        first,city_a,a,va=merge(EnvironmentDocument(),CityDocument(),preset,[0,0,0],0.)
        second,city_b,b,vb=merge(first,city_a,preset,[180,0,0],.4)
        bp_a,=a.values()
        bp_b,=b.values()
        self.assertNotEqual(va,vb)
        self.assertNotEqual(bp_a.building_id,bp_b.building_id)
        self.assertTrue(set(a).isdisjoint(b))
        self.assertEqual(1,len(set(first.data['sites'])))
        self.assertEqual(2,len(set(second.data['sites'])))
        self.assertEqual(2,len(city_b.data['placements']))
        self.assertTrue(all(city_b.data['placements'][k]==v for k,v in city_a.data['placements'].items()))
        protected=next(k for k,c in bp_b.project('components')['components'].items() if c['parameters'].get('kit_kind')=='BOX')
        def protect(d):
            d['components'][protected]['state']['lock']='LOCKED'
            d['components'][protected]['extensions']['example.edit']={'owner_like':bp_a.building_id}
        bp_b=bp_b.edited(protect)
        expected=[BuildingService(None,None).prepare(bp) for bp in (bp_a,bp_b)]
        cache=PlanCache()
        def prepare(bp):
            return BuildingService(None,None,cache=cache,reuse_village_kit=True).prepare(bp)
        with patch.object(kit_assembly,'assemble',wraps=kit_assembly.assemble) as generate_layout:
            actual=[prepare(bp_a),prepare(bp_b)]
            self.assertEqual(1,generate_layout.call_count)
            self.assertEqual(dict(full_plan_hits=0,full_plan_misses=2,kit_recipe_hits=1,kit_recipe_misses=1,
                                  kit_ram_hits=1,kit_disk_hits=0,kit_bytes_read=0,kit_bytes_stored=0),
                             cache.reuse_counts())
            prepare(bp_b)
            self.assertEqual(dict(full_plan_hits=1,full_plan_misses=2,kit_recipe_hits=2,kit_recipe_misses=1,
                                  kit_ram_hits=2,kit_disk_hits=0,kit_bytes_read=0,kit_bytes_stored=0),
                             cache.reuse_counts())
            cache.clear()
            self.assertTrue(all(value==0 for value in cache.reuse_counts().values()))
            prepare(bp_b)
            self.assertEqual(2,generate_layout.call_count)
        for (compiled,plan,changes),(normal,reference,ref_changes) in zip(actual,expected):
            self.assertEqual(compiled.dumps(),normal.dumps())
            self.assertEqual(plan.manifest(),reference.manifest())
            self.assertEqual([(c.component_id,c.payload_json) for c in plan.components],
                             [(c.component_id,c.payload_json) for c in reference.components])
            self.assertEqual(changes,ref_changes)
            self.assertEqual({'foreign_owner':'unchanged','nested':[None,17]},compiled.extension('example.future'))
        self.assertEqual('LOCKED',actual[1][0].component(protected)['state']['lock'])
        self.assertEqual({'owner_like':bp_a.building_id},actual[1][0].component(protected)['extensions']['example.edit'])
        self.assertTrue(set(actual[0][1].by_id).isdisjoint(actual[1][1].by_id))

    def test_different_resolved_parameters_miss_and_nonkit_uses_normal_compile(self):
        bp=create_blueprint('HOUSE',parameters={'building.style':'TOKYO_SHOWA','vegetation.count':0})
        edited=bp.edited(lambda d:d['parameters'].update({'entrance.bay':1}))
        # An exact parameter change must miss even if both layouts choose the same bay.
        cache=PlanCache()
        service=BuildingService(None,None,cache=cache,reuse_village_kit=True)
        with patch.object(kit_assembly,'assemble',wraps=kit_assembly.assemble) as generate_layout:
            service.prepare(bp)
            result=service.prepare(edited)
            self.assertEqual(2,generate_layout.call_count)
        self.assertEqual(result[1].manifest(),BuildingService(None,None).prepare(edited)[1].manifest())
        legacy=create_blueprint('HOUSE')
        with patch.object(kit_assembly,'assemble_cached',side_effect=AssertionError('nonkit entered cache')):
            self.assertEqual(BuildingService(None,None).prepare(legacy)[1].manifest(),service.prepare(legacy)[1].manifest())

    def test_disabled_ram_recipes_do_not_collect_or_look_up(self):
        bp=create_blueprint('HOUSE',parameters={'building.style':'TOKYO_SHOWA','vegetation.count':0})
        cache=PlanCache(max_entries=0)
        cache.configure_disk(None)
        service=BuildingService(None,None,cache=cache,reuse_village_kit=True)
        with (patch.object(kit_assembly,'assemble_cached',side_effect=AssertionError('disabled recipe path')),
              patch.object(cache,'get',side_effect=AssertionError('disabled plan lookup')),
              patch.object(cache,'put',side_effect=AssertionError('disabled plan storage'))):
            service.prepare(bp)
        self.assertEqual(dict(full_plan_hits=0,full_plan_misses=0,kit_recipe_hits=0,kit_recipe_misses=0,
                              kit_ram_hits=0,kit_disk_hits=0,kit_bytes_read=0,kit_bytes_stored=0),
                         cache.reuse_counts())

    def test_managed_recipe_preserves_exact_types_and_refuses_changed_files(self):
        # These values round-trip losslessly even though a canonical plan
        # string may normalize tuples and round small input differences.
        calls = [('foot', 'FOOTPRINT', 'SITE.FOOTPRINT', 'SITE', None,
                  (1.000000000001, -0.0, 0), 0, {'dimensions': (1, 2., 3)})]
        output = {'faces': [{'component_id': 'foot'}], 'omitted': [],
                  'levels': [{'polygon': [[0, 0], [1, 0], [0, 1]]}], 'module_contract': {}}
        expected = calls, output
        def reader(store, namespace='source'):
            cache = PlanCache(max_entries=0)
            cache.configure_disk(store, namespace)
            return cache
        with TemporaryDirectory() as root:
            store = ManagedCache(root, reserve=0)
            cache = reader(store)
            cache.store_kit_recipe('input', expected)
            fresh = reader(ManagedCache(root, reserve=0))
            value = fresh.kit_recipe('input')
            self.assertEqual(value, expected)
            self.assertEqual(fresh.reuse_counts()['kit_disk_hits'], 1)
            self.assertEqual(fresh.reuse_counts()['kit_ram_hits'], 0)
            self.assertEqual(value[0][0][5][1].hex(), (-0.).hex())
            self.assertIsNone(reader(store, 'different source').kit_recipe('input'))
            path, = list((Path(root) / 'managed-v1' / 'plan').glob('*.json'))
            external = b'preserve changed bytes'
            path.write_bytes(external)
            self.assertIsNone(fresh.kit_recipe('input'))
            fresh.store_kit_recipe('input', expected)
            self.assertEqual(path.read_bytes(), external)
        with TemporaryDirectory() as root:
            exhausted = reader(ManagedCache(root, quota=0, reserve=0))
            exhausted.store_kit_recipe('input', expected)
            self.assertIsNone(exhausted.kit_recipe('input'))
            self.assertEqual(exhausted.reuse_counts()['kit_bytes_stored'], 0)
