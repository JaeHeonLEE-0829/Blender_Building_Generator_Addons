import copy,json,math,subprocess,sys,unittest
from pathlib import Path
from building_creator.generators.countryside import countryside
from building_creator.core.cultivation import KEY,record,ROW_VERSION
from building_creator.application.commands.cultivation import edit,set_use
from building_creator.core.cultivation_surface import support,planting,height,row_frame
from building_creator.generators.cultivation_surface import geometry
from building_creator.core.values import digest


class CultivationRowsTests(unittest.TestCase):
    def field(self):
        e=countryside();pid=next(k for k,p in e.data['parcels'].items() if record(p));return e,pid

    def test_old_geometry_and_reader_keep_legacy_bytes_and_unknown_direction(self):
        e,pid=self.field();e=edit(e,pid,follow_terrain=True);p=e.data['parcels'][pid];surface=support(e,p);raw=e.dumps()
        code='import sys,json;sys.path.insert(0,sys.argv[1]);from building_creator.generators.cultivation_surface import geometry;from building_creator.core.values import digest;p,s=json.loads(sys.stdin.read());print(digest(geometry(p,"ANIME",s)))'
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.289.zip'
        run=subprocess.run([sys.executable,'-c',code,str(archive)],input=json.dumps([p,surface]),text=True,encoding='utf8',capture_output=True);self.assertEqual(0,run.returncode,run.stderr);self.assertEqual(digest(geometry(p,'ANIME',surface)),run.stdout.strip())
        unchanged=edit(e,pid,row_yaw=0.,follow_terrain=True);self.assertEqual(record(p),record(unchanged.data['parcels'][pid]));self.assertEqual(raw,e.dumps())
        opaque=e.edited(lambda d:d['parcels'][pid]['extensions'][KEY].update(row_yaw={'future':'preserve'}));changed=edit(opaque,pid,crop_height=.8,row_yaw=0.);self.assertEqual({'future':'preserve'},record(changed.data['parcels'][pid])['row_yaw'])
        with self.assertRaisesRegex(ValueError,'알 수 없는'):edit(opaque,pid,row_yaw=.7)
        rotated=edit(e,pid,row_yaw=.7)
        code='import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s'
        run=subprocess.run([sys.executable,'-c',code,str(archive)],input=rotated.dumps(),text=True,encoding='utf8',capture_output=True);self.assertEqual(0,run.returncode,run.stderr)

    def test_rotated_concave_sloped_rows_are_clipped_supported_and_id_independent(self):
        from building_creator.core.city import CityDocument
        from building_creator.application.commands.parcels import edit as boundary_edit
        from building_creator.application.commands.environment import height_stroke
        from building_creator.core.environment import polygon_distance
        e,pid=self.field();e=edit(e,pid,follow_terrain=True);p=e.data['parcels'][pid];a,b=p['polygon'][0];c,d=p['polygon'][2];city=CityDocument().edited(lambda x:x.update(version='1.2.0'))
        for action,index,pos in [('MOVE',2,[c,b+17]),('ADD',2,[a+17,b+17]),('ADD',3,[a+17,d])]:e,city,_=boundary_edit(e,city,p['region_id'],pid,action,index=index,position=pos)
        e=height_stroke(e,p['ground_id'],[a+8,b+8],9.,.8);before=e.dumps();r=edit(e,pid,row_yaw=math.radians(37));p=r.data['parcels'][pid];self.assertEqual(ROW_VERSION,record(p)['version']);self.assertEqual(before,e.dumps())
        surface=support(r,p);g=geometry(p,'ANIME',surface);inside,rows,plants=planting(p);to_row,_=row_frame(p)
        self.assertGreater(len(rows),5);self.assertGreater(len(plants),50)
        for i,j,x,y in plants:
            self.assertLess(polygon_distance(x,y,inside),-.17);self.assertLess(min(abs(row-to_row((x,y))[0]) for row in rows),1e-8)
        for i in g['crop_root_indices']:
            q=g['vertices'][i];self.assertLess(abs(q[2]-height(surface,*q[:2])-.105),1e-8)
        other=copy.deepcopy(p);other['owner_id']='different';other['point_ids']=list(reversed(other['point_ids']));self.assertEqual(g,geometry(other,'ANIME',surface))
        for k in e.data:
            if k not in ('revision','parcels'):self.assertEqual(e.data[k],r.data[k],k)

    def test_archive_restore_and_zero_angle_preserve_exact_authored_direction(self):
        from building_creator.core.cultivation_use import history
        from building_creator.generators.environment import EnvironmentGenerator
        e,pid=self.field();r=edit(e,pid,follow_terrain=True,row_yaw=-math.pi/3);value=record(r.data['parcels'][pid]);general=set_use(r,pid,'TO_GENERAL');self.assertEqual(value,history(general.data['parcels'][pid])['records'][digest(value)])
        restored=set_use(general,pid,'RESTORE',history_id=digest(value));self.assertEqual(value,record(restored.data['parcels'][pid]));zero=edit(restored,pid,row_yaw=0.,follow_terrain=True);self.assertEqual(ROW_VERSION,record(zero.data['parcels'][pid])['version'])
        planner=EnvironmentGenerator(_development_regions=('COUNTRYSIDE',));a=planner.generate(r);b=EnvironmentGenerator(_development_regions=('COUNTRYSIDE',)).generate(restored);self.assertEqual({x.component_id:x.hash for x in a.components},{x.component_id:x.hash for x in b.components})

    def test_invalid_flat_locked_future_values_block_without_mutation(self):
        from building_creator.core.environment import EnvironmentDocument
        e,pid=self.field();raw=e.dumps()
        for value in (True,float('nan'),float('inf'),math.pi+.01):
            with self.assertRaises(ValueError):edit(e,pid,row_yaw=value,follow_terrain=True)
        with self.assertRaisesRegex(ValueError,'지형 추종'):edit(e,pid,row_yaw=.7)
        locked=e.edited(lambda d:d['parcels'][pid].update(locked=True))
        with self.assertRaisesRegex(ValueError,'잠금'):edit(locked,pid,row_yaw=.7,follow_terrain=True)
        r=edit(e,pid,row_yaw=.7,follow_terrain=True);d=r.to_dict();d['parcels'][pid]['extensions'][KEY]['version']='9.0.0';self.assertTrue(EnvironmentDocument(d).read_only);self.assertEqual(raw,e.dumps())


if __name__=='__main__':unittest.main()
