from copy import deepcopy
import unittest
import test_ground_modes as ground_tests
from building_creator.application.commands.ground import apply_village,copy_surface,unapply_to_link,move_applied_village,_same_record_values
from building_creator.application.commands.village import merge,transform,remove
from building_creator.application.commands.environment import height_stroke
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.core.environment import EnvironmentDocument


class TerrainApplicationUnitTests(unittest.TestCase):
    def test_applied_move_keeps_local_authority_and_rebuilds_explicit_layer(self):
        f,e,c,gid,vid=self.setup_plan();applied,town=apply_village(e,c,vid,gid);before=applied.dumps()
        source=next(k for k,g in applied.data['grounds'].items() if g.get('owner_id')==vid);old_app=deepcopy(applied.data['grounds'][gid]['applications'][source]);frame=applied.data['villages'][vid]['frame_id']
        moved,new_city,report=move_applied_village(applied,town,vid,[104,0,0],0)
        self.assertEqual(before,applied.dumps());self.assertEqual(town.dumps(),new_city.dumps());self.assertEqual([104,0,0],moved.data['frames'][frame]['origin'])
        self.assertEqual(applied.data['sites'],moved.data['sites']);self.assertEqual(applied.data['vegetation'],moved.data['vegetation']);self.assertEqual(old_app['source'],moved.data['grounds'][gid]['applications'][source]['source'])
        self.assertEqual('MOVE',report['transition']);self.assertEqual(gid,moved.data['grounds'][source]['application_target'])
        locked=applied.edited(lambda d:d['grounds'][source].update(locked=True))
        with self.assertRaises(ValueError):move_applied_village(locked,town,vid,[104,0,0],0)

    def test_ground_lifecycle_never_downgrades_a_supported_modern_document(self):
        f,env,city,target,owner=self.setup_plan()
        for version in ('1.39.0','1.49.0'):
            with self.subTest(version=version):
                # A protected v4 surface cannot be serialized at either 1.2 or 1.3.
                def modernize(d):
                    d['version']=version
                    for ground in d['grounds'].values():
                        if ground['kind']=='TERRAIN':
                            ground['surface_version']=4
                current=env.edited(modernize)
                self.assertFalse(current.read_only)
                before=current.dumps()
                applied,town=apply_village(current,city,owner,target)
                self.assertEqual(before,current.dumps())
                self.assertEqual(version,applied.data['version'])
                self.assertFalse(applied.read_only)
                moved,town,_=move_applied_village(applied,town,owner,[104,0,0],0)
                linked,town,_=unapply_to_link(moved,town,owner)
                self.assertEqual(version,linked.data['version'])
                self.assertEqual('LINK',linked.data['villages'][owner]['ground_mode'])
                self.assertEqual(city.dumps(),town.dumps())
                removed,_,_=remove(moved,town,owner,True)
                self.assertEqual(version,removed.data['version'])
                self.assertEqual(current.data['grounds'][target],removed.data['grounds'][target])

    def test_archived_site_and_road_records_compare_without_dictionary_order_dependence(self):
        a=[{'id':'a','extra':{'number':1.0}},{'id':'b'}]
        self.assertTrue(_same_record_values(a,list(reversed(a))))
        self.assertFalse(_same_record_values(a,[{'id':'a','extra':{'number':1}},{'id':'b'}]))
        self.assertFalse(_same_record_values(a,[a[0],a[0]]))

    def test_explicit_applied_village_deletion_removes_layer_and_retains_target(self):
        f,e,c,gid,vid=self.setup_plan();applied,town=apply_village(e,c,vid,gid);raw=applied.dumps();base=deepcopy(e.data['grounds'][gid])
        with self.assertRaisesRegex(ValueError,'명시적으로'):remove(applied,town,vid,False)
        result,new_city,_=remove(applied,town,vid,True)
        self.assertEqual(raw,applied.dumps());self.assertNotIn(vid,result.data['villages']);self.assertEqual(base,result.data['grounds'][gid]);self.assertFalse(any(p.get('owner_id')==vid for p in new_city.data['placements'].values()))

    def test_explicit_unapply_keeps_links_sources_and_rejects_unknown_application_data(self):
        f,e,c,gid,vid=self.setup_plan();applied,town=apply_village(e,c,vid,gid);raw=applied.dumps()
        source=next(k for k,g in applied.data['grounds'].items() if g.get('owner_id')==vid)
        app=deepcopy(applied.data['grounds'][gid]['applications'][source]);changed,city,report=unapply_to_link(applied,town,vid)
        self.assertEqual(raw,applied.dumps());self.assertEqual(town.dumps(),city.dumps())
        self.assertEqual([(gid,source)],report['ground_pairs']);self.assertEqual('LINK',changed.data['villages'][vid]['ground_mode'])
        self.assertEqual(gid,changed.data['grounds'][source]['target_ground_id']);self.assertNotIn('application_target',changed.data['grounds'][source]);self.assertNotIn('applications',changed.data['grounds'][gid])
        self.assertEqual(app['source']['ground'],changed.data['grounds'][source]['template']);self.assertEqual(app['source']['strokes'],changed.data['grounds'][source]['source_strokes'])
        self.assertEqual(changed.dumps(),EnvironmentDocument.loads(changed.dumps()).dumps())
        for change in (lambda d:d['grounds'][gid]['applications'][source]['extensions'].update(vendor={'keep':1}),lambda d:d['grounds'][source].update(locked=True),lambda d:d['grounds'][gid]['applications'][source].update(future='preserve')):
            protected=applied.edited(change)
            with self.assertRaises(ValueError):unapply_to_link(protected,town,vid)

    def setup_plan(self):
        f=ground_tests.GroundModesTests();f.setUp();mesh=ground_tests.grid(100,-2);e,c,gid=copy_surface(f.env,f.city,mesh,[])
        e,c,designs,vid=merge(e,c,f.preset,[100,0,0],validate=False)
        return f,e,c,gid,vid

    def test_explicit_version_deterministic_local_surface_and_base_metadata(self):
        f,e,c,gid,vid=self.setup_plan();before=e.dumps();city=c.dumps();base=deepcopy(e.data['grounds'][gid])
        desired,town=apply_village(e,c,vid,gid);self.assertEqual('1.3.0',desired.data['version']);self.assertEqual(before,e.dumps());self.assertEqual(city,town.dumps())
        self.assertEqual(base['mesh'],desired.data['grounds'][gid]['mesh']);self.assertEqual(base['material_refs'],desired.data['grounds'][gid]['material_refs'])
        generator=EnvironmentGenerator();a=generator.generate(desired);b=generator.generate(desired);self.assertEqual(a.hash,b.hash)
        geometry=next(x.payload['geometry'] for x in a.components if x.geometry_value('ground_id')==gid)
        self.assertTrue(any(v[2]==0 for v in geometry['vertices']));self.assertTrue(all(v[2]==-2 for v in geometry['vertices'] if abs(v[0]-100)>=20 or abs(v[1])>=20))
        self.assertEqual(desired.dumps(),EnvironmentDocument.loads(desired.dumps()).dumps());future=desired.to_dict();future['version']='99.0.0';self.assertTrue(EnvironmentDocument(future).read_only)

    def test_protected_moves_repeat_apply_delete_and_brush_are_explicit(self):
        f,e,c,gid,vid=self.setup_plan();desired,town=apply_village(e,c,vid,gid)
        for action in (lambda:transform(desired,vid,[110,0,0],0),lambda:apply_village(desired,c,vid,gid),lambda:remove(desired,c,vid),lambda:height_stroke(desired,gid,[100,0,0],4,1)):
            with self.assertRaises(ValueError):action()

    def test_invalid_target_lock_blend_and_frame_do_not_fall_back(self):
        f,e,c,gid,vid=self.setup_plan();before=e.dumps()
        for target,blend in (('missing',4),(gid,0),(gid,float('nan'))):
            with self.assertRaises(ValueError):apply_village(e,c,vid,target,blend)
        locked=e.edited(lambda d:d['grounds'][gid].update(locked=True))
        with self.assertRaises(ValueError):apply_village(locked,c,vid,gid)
        applied,_=apply_village(e,c,vid,gid)
        with self.assertRaises(ValueError):applied.edited(lambda d:d['frames'][d['grounds'][gid]['frame_id']]['origin'].__setitem__(0,20))
        self.assertEqual(before,e.dumps())

    def test_source_strokes_and_unknown_nested_values_survive_explicit_application(self):
        f,e,c,gid,vid=self.setup_plan();source=next(k for k,g in e.data['grounds'].items() if g.get('owner_id')==vid)
        e=height_stroke(e,source,[100,10,0],3,.2)
        e=e.edited(lambda d:(d['grounds'][gid]['extensions'].update(future={'a':[1,{'b':2}]}),d['strokes'][-1].update(future={'unknown':[3,4]})))
        raw=e.dumps();desired,_=apply_village(e,c,vid,gid)
        self.assertEqual(e.data['grounds'][gid]['extensions'],desired.data['grounds'][gid]['extensions'])
        self.assertEqual(e.data['strokes'][-1],desired.data['grounds'][gid]['applications'][source]['source']['strokes'][0])
        self.assertEqual(e.data['seed'],desired.data['seed']);self.assertEqual(raw,e.dumps())

