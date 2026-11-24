import copy,json,math,subprocess,sys,unittest
from pathlib import Path
from building_creator.generators.countryside import countryside
from building_creator.core.cultivation import KEY,record,SURFACE_VERSION
from building_creator.application.commands.cultivation import edit
from building_creator.application.commands.parcels import edit as parcel_edit
from building_creator.application.commands.environment import height_stroke
from building_creator.core.cultivation_surface import support,height,planting,inset
from building_creator.core.values import digest


class CultivationSurfaceTests(unittest.TestCase):
    def field(self):
        e=countryside();pid=next(k for k,p in e.data['parcels'].items() if record(p));return e,pid

    def concave(self,e,pid):
        from building_creator.core.city import CityDocument
        city=CityDocument().edited(lambda d:d.update(version='1.2.0'))
        p=e.data['parcels'][pid];a,b=p['polygon'][0];c,d=p['polygon'][2];x=a+(c-a)*.6;y=b+(d-b)*.6
        for action,index,pos in [('MOVE',2,[c,y]),('ADD',2,[x,y]),('ADD',3,[x,d])]:e,city,_=parcel_edit(e,city,p['region_id'],pid,action,index=index,position=pos)
        return e

    def test_legacy_bytes_geometry_and_old_reader_are_preserved(self):
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.generators.cultivation import geometry
        e,pid=self.field();p=e.data['parcels'][pid];raw=e.dumps();original=digest(geometry(p,'ANIME'))
        code='import sys;sys.path.insert(0,sys.argv[1]);from building_creator.generators.cultivation import geometry;from building_creator.core.values import digest;from building_creator.core.environment import EnvironmentDocument;import json;p=json.loads(sys.stdin.read());print(digest(geometry(p,"ANIME")))'
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.281.zip'
        run=subprocess.run([sys.executable,'-c',code,str(archive)],input=json.dumps(p),text=True,encoding='utf8',capture_output=True);self.assertEqual(0,run.returncode,run.stderr);self.assertEqual(original,run.stdout.strip());self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps())
        changed=edit(e,pid,follow_terrain=True);self.assertEqual(raw,e.dumps())
        code='import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s'
        run=subprocess.run([sys.executable,'-c',code,str(archive)],input=changed.dumps(),text=True,encoding='utf8',capture_output=True);self.assertEqual(0,run.returncode,run.stderr)

    def test_concave_existing_parcel_tools_keep_ids_and_other_authority(self):
        e,pid=self.field();old=e.data['parcels'][pid];raw=e.dumps();new=self.concave(edit(e,pid,follow_terrain=True),pid)
        self.assertEqual(6,len(new.data['parcels'][pid]['polygon']));self.assertTrue(set(old['point_ids'])<=set(new.data['parcels'][pid]['point_ids']))
        for k in e.data:
            if k not in ('revision','parcels'):self.assertEqual(e.data[k],new.data[k],k)
        for k,p in e.data['parcels'].items():
            if k!=pid:self.assertEqual(p,new.data['parcels'][k])
        self.assertEqual(raw,e.dumps());self.assertEqual(SURFACE_VERSION,record(new.data['parcels'][pid])['version'])

    def test_conforming_actual_triangle_support_and_deterministic_unscaled_crops(self):
        from building_creator.generators.cultivation_surface import geometry
        from building_creator.core.environment import polygon_distance
        e,pid=self.field();e=self.concave(edit(e,pid,follow_terrain=True),pid);p=e.data['parcels'][pid];a,b=p['polygon'][0];c,d=p['polygon'][2]
        e=height_stroke(e,p['ground_id'],[a+8,b+8],9.,.8);p=e.data['parcels'][pid];surface=support(e,p);g=geometry(p,'ANIME',surface)
        self.assertGreater(max(q[2] for q in g['support_points']),.5);self.assertGreater(g['crop_count'],100)
        for i in range(len(g['support_points'])):
            q=g['vertices'][i];self.assertLess(abs(q[2]-height(surface,*q[:2])),1e-8)
        inside,_,_=planting(p)
        for i in g['crop_root_indices']:
            q=g['vertices'][i];self.assertLess(abs(q[2]-height(surface,*q[:2])-.105),1e-8);self.assertLess(polygon_distance(*q[:2],inside),0)
        q=copy.deepcopy(p);q['owner_id']='different';q['point_ids']=list(reversed(q['point_ids']));self.assertEqual(g,geometry(q,'ANIME',surface));self.assertNotEqual(g['faces'],geometry(p,'REALISTIC',surface)['faces'])

    def test_steep_collapsed_unknown_and_locked_data_block_without_mutating_source(self):
        e,pid=self.field();raw=e.dumps();p=e.data['parcels'][pid]
        for key in ('locked','detached','user_modified','overrides'):
            locked=e.edited(lambda d:d['parcels'][pid]['extensions'][KEY].update({key:True}))
            with self.assertRaisesRegex(ValueError,'잠금'):edit(locked,pid,follow_terrain=True)
        opaque=e.edited(lambda d:d['parcels'][pid]['extensions'][KEY].update(support={'future':'keep'}))
        with self.assertRaisesRegex(ValueError,'알 수 없는'):edit(opaque,pid,follow_terrain=True)
        new=edit(e,pid,follow_terrain=True);a,b=p['polygon'][0]
        with self.assertRaisesRegex(ValueError,'35%'):height_stroke(new,p['ground_id'],[a+8,b+8],4.,4.)
        with self.assertRaises(ValueError):inset([[0,0],[8,0],[8,8],[7.8,8],[7.8,1],[0,1]],.6)
        with self.assertRaisesRegex(ValueError,'자동 되돌리'):edit(new,pid,follow_terrain=False)
        self.assertEqual(raw,e.dumps())

    def test_new_surface_plan_changes_only_selected_crop_and_annotation(self):
        from building_creator.generators.environment import EnvironmentGenerator
        e,pid=self.field();generator=EnvironmentGenerator(_development_regions=('COUNTRYSIDE',));before=generator.generate(e);new=edit(e,pid,follow_terrain=True);after=generator.generate(new)
        self.assertEqual(set(before.by_id),set(after.by_id));changed=[c.component['semantic'] for c in after.components if c.hash!=before.by_id[c.component_id].hash]
        self.assertEqual({'cultivation:'+pid},set(changed));self.assertEqual(0,generator.metrics['terrain_generated']);self.assertEqual(0,generator.metrics['shared_buildings_compiled'])


if __name__=='__main__':unittest.main()
