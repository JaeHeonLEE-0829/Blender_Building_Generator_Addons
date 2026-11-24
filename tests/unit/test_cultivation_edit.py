import unittest
from building_creator.generators.countryside import countryside
from building_creator.application.commands.cultivation import edit,boundary
from building_creator.core.cultivation import KEY,record
from building_creator.generators.environment import EnvironmentGenerator


class CultivationEditTests(unittest.TestCase):
    def field(self):
        e=countryside();pid=next(k for k,p in e.data['parcels'].items() if record(p));return e,pid

    def test_explicit_resize_settings_keep_ids_opaque_data_and_all_other_authority(self):
        e,pid=self.field()
        def author(d):
            p=d['parcels'][pid];p['polygon']=p['polygon'][1:]+p['polygon'][:1];p['point_ids']=p['point_ids'][1:]+p['point_ids'][:1];p['extensions'][KEY]['extensions']['future']={'typed':[1,False,'keep']};p['extra']={'value':'retain'}
        e=e.edited(author);raw=e.dumps();before=e.data['parcels'][pid];box=boundary(before);g=EnvironmentGenerator(_development_regions=('COUNTRYSIDE',));old=g.generate(e)
        changed=edit(e,pid,center_x=box['center_x']+.35,width=box['width']+1.1,crop_height=.87,seed=18446744073709551615)
        self.assertEqual(before['point_ids'],changed.data['parcels'][pid]['point_ids']);self.assertEqual(before['extra'],changed.data['parcels'][pid]['extra']);self.assertEqual(record(before)['extensions'],record(changed.data['parcels'][pid])['extensions'])
        for category in ('grounds','regions','roads','sites','water_nodes','water_edges','vegetation','frames'):self.assertEqual(e.data[category],changed.data[category])
        for key,p in e.data['parcels'].items():
            if key!=pid:self.assertEqual(p,changed.data['parcels'][key])
        plan=g.generate(changed);self.assertEqual(set(old.by_id),set(plan.by_id));self.assertEqual(0,g.metrics['terrain_generated']);self.assertEqual(0,g.metrics['shared_buildings_compiled']);self.assertEqual(raw,e.dumps())

    def test_invalid_scope_collision_support_and_locks_keep_original(self):
        e,pid=self.field();raw=e.dumps();box=boundary(e.data['parcels'][pid])
        for fields in ({'width':0},{'center_x':200},{'center_y':0},{'center_x':-box['center_x']},{'crop_height':-1},{'row_spacing':0},{'seed':1.5}):
            with self.assertRaises(ValueError):edit(e,pid,**fields)
            self.assertEqual(raw,e.dumps())
        for locked in [e.edited(lambda d:d['parcels'][pid].update(locked=True)),e.edited(lambda d:d['parcels'][pid]['extensions'][KEY].update(user_modified=True))]:
            with self.assertRaisesRegex(ValueError,'잠금'):edit(locked,pid,crop_height=.8)

    def test_unchanged_authority_doubles_and_large_seed_are_not_reformatted(self):
        e,pid=self.field();raw=e.dumps();p=e.data['parcels'][pid]
        same=edit(e,pid,**boundary(p),seed=record(p)['seed'],crop_height=record(p)['crop_height'])
        self.assertIs(e,same);self.assertEqual(raw,same.dumps())
