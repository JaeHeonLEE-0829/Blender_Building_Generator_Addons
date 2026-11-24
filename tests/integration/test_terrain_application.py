"""Private Blender scenes: distinct third mode, actual deformations and recovery."""
from pathlib import Path
import sys,unittest,json,time
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
from test_ground_modes import GroundModesIntegrationTests,inventory,drain
from building_creator.blender.terrain_application import proposal
from building_creator.blender.ground_runtime import link_proposal
from building_creator.blender.ground_sources import source_evidence,validate_links
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.application.commands.village import capture,merge
from building_creator.validation.reconciliation import reconcile
from building_creator.core.values import digest
from unittest.mock import patch
from threading import Event
import bpy


class TerrainApplicationTests(GroundModesIntegrationTests):
    def test_original_applied_ground_recovery_preview_cancel_and_commit(self):
        from building_creator.application.commands.village import remove
        from building_creator.blender.village_linked_ground import capture as capture_ground
        from building_creator.blender.persistence import villages
        from building_creator.operators.village import _drafts,cancel_all
        from tempfile import TemporaryDirectory
        source,original,target,gid,merged,town,designs,vid=self.setup_application()
        desired,town,bindings,_=proposal(self.scene,merged,town,vid,target)
        self.import_commit(desired,town,designs,bindings)
        applied=load_environment(self.scene);town=load_city(self.scene)
        sid=next(k for k,g in applied.data['grounds'].items() if g.get('owner_id')==vid)
        copied,check=capture_ground(self.scene,applied,vid);check()
        preset=capture(copied,town,vid,designs)
        deleted,remaining,_=remove(applied,town,vid,remove_terrain=True)
        self.publish({'environment':deleted,'city':remaining})
        before=self.state();ids=inventory();self.scene.bc_environment.ground=target
        with TemporaryDirectory() as tmp:
            path=villages.write(Path(tmp)/'applied.bcvillage.json',preset)
            try:
                from building_creator.application.commands.village_exact_recovery import prepare
                from building_creator.blender import runtime
                from building_creator.blender.village_runtime import commit_steps
                recovered=prepare(deleted,remaining,preset,restore_link=True)
                def fault(stage):
                    if stage=='PRECOMMIT':raise RuntimeError('injected applied recovery failure')
                with runtime.MutationGuard(),self.assertRaisesRegex(Exception,'injected applied recovery failure'):
                    drain(commit_steps(self.scene,deleted,recovered['environment'],remaining,recovered['city'],recovered['blueprints'],fault=fault))
                self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path),recover_link=True))
                self.assertEqual(sid,_drafts[self.scene.as_pointer()]['recovery_link_id'])
                self.assertTrue(_drafts[self.scene.as_pointer()]['terrain_transition']['affected_bounds'])
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'))
                self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path),recover_link=True))
                old=target.data.vertices[0].co.copy();target.data.vertices[0].co.z+=.1;target.data.update();self.scene.view_layers[0].update()
                self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='APPLY'))
                self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertNotEqual(tuple(old),tuple(target.data.vertices[0].co))
                target.data.vertices[0].co=old;target.data.update();self.scene.view_layers[0].update()
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path),recover_link=True))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
                restored=load_environment(self.scene)
                self.assertEqual(applied.data['grounds'][gid],restored.data['grounds'][gid])
                self.assertEqual(applied.data['grounds'][sid],restored.data['grounds'][sid])
                self.assertEqual(original,source_evidence(self.scene,source))
            finally:cancel_all()

    def road_village(self):
        from building_creator.generators.environment import hillside
        from building_creator.core.city import CityDocument,placement,footprint
        from building_creator.profiles.authoring import create_blueprint
        from building_creator.application.commands.environment import connect_placement,height_stroke
        from building_creator.application.commands.village import group_existing
        from building_creator.blender import runtime
        from building_creator.blender.village_runtime import commit_steps
        env=hillside(size=32,road=True);gid=next(iter(env.data['grounds']))
        def flat(d):
            d['grounds'][gid].update(slope=[0,0],amplitude=0)
            for r in d['roads'].values():r.update(points=[[-16,-11,.06],[16,-11,.06]],width=4,sidewalk=1)
        env=env.edited(flat);city=CityDocument()
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0,'site.width':6,'site.depth':5})
        for x in (-8,8):
            p=placement(bp.building_id,(x,0,0))
            city=city.edited(lambda d,p=p:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'Shared house'}),d['placements'].__setitem__(p['placement_id'],p)))
            env,city=connect_placement(env,city,p['placement_id'],footprint(bp.parameters),gid,margin=1)
        env=height_stroke(env,gid,[0,10,0],4,.4)
        env,city,vid=group_existing(env,city,'Road and brushed terrain',pivot=[0,0,0])
        with runtime.MutationGuard():drain(commit_steps(self.scene,None,env,None,city,{bp.building_id:bp}))
        return env,city,vid,{bp.building_id:bp}

    def setup_application(self,hole=False):
        env,city,vid,bps=self.village(buildings=True);preset=capture(env,city,vid,bps)
        source=self.source(x=-100,z=-2,hole=hole);source.rotation_euler.z=0;source.scale=(1,1,1);self.scene.view_layers[0].update()
        original=source_evidence(self.scene,source);copied,target=self.copy(source)
        env,city=load_environment(self.scene),load_city(self.scene)
        merged,town,designs,other=merge(env,city,preset,[100,0,0],validate=False)
        return source,original,target,copied['ground_id'],merged,town,designs,other

    def test_apply_copy_changes_target_not_source_and_keeps_outside_attributes_rows(self):
        source,original,target,gid,merged,town,designs,vid=self.setup_application()
        before_env=load_environment(self.scene);before_mesh=[list(v.co) for v in target.data.vertices];mat=target.data.materials[0].as_pointer()
        with self.assertRaises(ValueError):link_proposal(self.scene,merged,town,vid,target)
        desired,city,bindings,report=proposal(self.scene,merged,town,vid,target)
        self.assertEqual('1.3.0',desired.data['version']);self.assertEqual(town.dumps(),city.dumps());self.assertTrue(report['affected_bounds'])
        self.assertEqual(before_env.data['grounds'][gid]['mesh'],desired.data['grounds'][gid]['mesh'])
        self.assertEqual(merged.data['vegetation'],desired.data['vegetation'])
        self.import_commit(desired,city,designs,bindings)
        after=[list(v.co) for v in target.data.vertices]
        self.assertTrue(any(a!=b for a,b in zip(before_mesh,after)));self.assertEqual(mat,target.data.materials[0].as_pointer())
        self.assertTrue(all(a==b for a,b in zip(before_mesh,after) if abs(a[0]-100)>=20 or abs(a[1])>=20))
        self.assertEqual(original,source_evidence(self.scene,source));validate_links(self.scene,desired)
        self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(desired.building_id)))

    def test_apply_failures_and_cancel_after_target_mutation_restore_raw_and_ids(self):
        source,original,target,gid,merged,town,designs,vid=self.setup_application();desired,city,bindings,_=proposal(self.scene,merged,town,vid,target)
        before=self.state();ids=inventory();pointer=target.data.as_pointer()
        for stage in ('BEFORE','SOURCE','PRECOMMIT'):
            def fault(at):
                if at==stage:raise RuntimeError('Injected '+stage)
            with self.assertRaises(Exception):self.import_commit(desired,city,designs,bindings,fault=fault)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(pointer,target.data.as_pointer())
        apply=EnvironmentAdapter.apply;stop=Event()
        def applied(adapter,change,context):
            result=apply(adapter,change,context)
            if target.data.as_pointer()!=pointer:stop.set()
            return result
        with patch.object(EnvironmentAdapter,'apply',applied),self.assertRaises(Exception):self.import_commit(desired,city,designs,bindings,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(pointer,target.data.as_pointer());self.assertEqual(original,source_evidence(self.scene,source))
        persist=EnvironmentAdapter.persist
        def persisted(adapter,*args):persist(adapter,*args);raise RuntimeError('Injected after persist')
        with patch.object(EnvironmentAdapter,'persist',persisted),self.assertRaises(Exception):self.import_commit(desired,city,designs,bindings)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(pointer,target.data.as_pointer())

    def test_apply_external_missing_locked_detached_and_edited_targets_block(self):
        source,original,target,gid,merged,town,designs,vid=self.setup_application();before=self.state();ids=inventory()
        for obj in (None,source):
            with self.assertRaises(ValueError):proposal(self.scene,merged,town,vid,obj)
        for key in ('bc_locked','bc_detached'):
            target[key]=True
            with self.assertRaises(ValueError):proposal(self.scene,merged,town,vid,target)
            del target[key]
        target.data.vertices[0].co.z+=.1;self.scene.view_layers[0].update()
        with self.assertRaises(ValueError):proposal(self.scene,merged,town,vid,target)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_apply_generated_terrain_retains_remote_meshes_and_existing_remote_foliage(self):
        from copy import deepcopy
        from building_creator.core.values import new_id
        from building_creator.generators.environment import hillside
        source,original,unused,unused_gid,merged,town,designs,vid=self.setup_application()
        # A second, explicitly created editable terrain target; no target is inferred.
        env=load_environment(self.scene);city=load_city(self.scene);raw=hillside(size=64,origin=(100,0,-2),road=False)
        target_gid=next(iter(raw.data['grounds']));fid=new_id('frame')
        def add(d):
            d['frames'][fid]={'owner_id':env.building_id,'origin':[0,0,0],'yaw':0}
            d['grounds'][target_gid]={**deepcopy(raw.data['grounds'][target_gid]),'slope':[0,0],'amplitude':0,'owner_id':env.building_id,'frame_id':fid}
            rows={'GRASS':[[128,28,-2,1,.3,1,991]],'ROCK':[],'SHRUB':[],'TREE':[]}
            d['vegetation'][target_gid]={'owner_id':env.building_id,'frame_id':fid,'density':.035,'seed':42,'resource_version':4,'layout_version':3,'mix':[.12,.23,.53,.12],'exclusions':[],'frozen_points':rows,'layout_hash':digest(rows)}
        self.scene.bc_environment.ground=None;self.scene.bc_environment.ground_requested=False
        env=env.edited(add);self.publish({'environment':env,'city':city})
        # Retain the independently forked incoming village while adding the target.
        final=merged.to_dict();final['grounds'][target_gid]=env.to_dict()['grounds'][target_gid];final['frames'][fid]=env.to_dict()['frames'][fid];final['vegetation'][target_gid]=env.to_dict()['vegetation'][target_gid]
        from building_creator.core.environment import EnvironmentDocument
        merged=EnvironmentDocument(final);target=next(o for o in self.scene.objects if o.name.startswith('terrain:'+target_gid+':'))
        pointers={o['bc_environment_component']:o.data.as_pointer() for o in self.scene.objects if o.name.startswith('terrain:'+target_gid+':')}
        desired,city,bindings,_=proposal(self.scene,merged,town,vid,target);self.import_commit(desired,city,designs,bindings)
        now={o['bc_environment_component']:o.data.as_pointer() for o in self.scene.objects if o.name.startswith('terrain:'+target_gid+':')}
        self.assertTrue(any(now[k]!=v for k,v in pointers.items()));self.assertTrue(any(now[k]==v for k,v in pointers.items()));validate_links(self.scene,desired)
        self.assertEqual(original,source_evidence(self.scene,source))

    def test_apply_native_import_preview_cancel_confirm_and_changed_boundary(self):
        import tempfile
        from building_creator.blender.adapters.execution import load_blueprint
        source,original,target,gid,merged,town,designs,vid=self.setup_application()
        env,city=load_environment(self.scene),load_city(self.scene);first=next(iter(env.data['villages']))
        preset=capture(env,city,first,{bid:load_blueprint(bid) for bid in city.data['designs']})
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'source.bcvillage.json';path.write_text(json.dumps(preset),encoding='utf8')
            self.scene.cursor.location=(100,0,0);self.scene.bc_environment.ground=target;self.scene.bc_environment.village_ground_mode='APPLY_TERRAIN'
            before=self.state();ids=inventory()
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='IMPORT',filepath=str(path)))
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='IMPORT',filepath=str(path)))
            self.scene.bc_environment.terrain_blend=5
            self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='APPLY'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            self.scene.bc_environment.terrain_blend=4
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
            self.assertEqual('APPLY_TERRAIN',load_environment(self.scene).data['villages'][next(v for v in load_environment(self.scene).data['villages'] if v!=first)]['ground_mode'])
            self.assertEqual(original,source_evidence(self.scene,source))

    def test_apply_holes_outside_old_protected_region_and_changed_preview_target_block(self):
        from building_creator.core.values import new_id
        source,original,target,gid,merged,town,designs,vid=self.setup_application()
        env=load_environment(self.scene);before=self.state();ids=inventory()
        region=new_id('region');frame=env.data['grounds'][gid]['frame_id']
        locked=merged.edited(lambda d:d['regions'].__setitem__(region,{'ground_id':gid,'owner_id':env.building_id,'frame_id':frame,'kind':'RESIDENTIAL','bounds':[101,1,103,3],'locked':True}))
        with self.assertRaisesRegex(ValueError,'보호'):proposal(self.scene,locked,town,vid,target)
        outside=merged.edited(lambda d:d['frames'][d['villages'][vid]['frame_id']]['origin'].__setitem__(0,150))
        with self.assertRaises(ValueError):proposal(self.scene,outside,town,vid,target)
        desired,city,bindings,_=proposal(self.scene,merged,town,vid,target)
        target.data.vertices[0].co.z+=.25;self.scene.view_layers[0].update()
        with self.assertRaises(ValueError):self.import_commit(desired,city,designs,bindings)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_apply_does_not_fill_holes_or_change_frozen_rows_to_make_contact(self):
        source,original,target,gid,merged,town,designs,vid=self.setup_application(hole=True);before=self.state();ids=inventory()
        with self.assertRaisesRegex(ValueError,'빈 공간'):proposal(self.scene,merged,town,vid,target)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_apply_roads_access_brushed_source_and_target_attributes(self):
        from building_creator.application.commands.environment import height_stroke
        env,city,vid,bps=self.road_village();preset=capture(env,city,vid,bps)
        source=self.source(x=-100,z=-2);source.rotation_euler.z=0;source.scale=(1,1,1);self.scene.view_layers[0].update()
        # A sufficiently fine existing triangulated topology; application never remeshes.
        vertices=[[-32+2*i,-32+2*j,0] for j in range(33) for i in range(33)];faces=[]
        for j in range(32):
            for i in range(32):
                k=j*33+i;faces.extend([[k,k+1,k+34],[k,k+34,k+33]])
        source.data.clear_geometry();source.data.from_pydata(vertices,[],faces)
        source.data.attributes.new('future_weight','FLOAT','POINT')
        source.data.update();self.scene.view_layers[0].update()
        original=source_evidence(self.scene,source);copied,target=self.copy(source)
        env,city=load_environment(self.scene),load_city(self.scene)
        merged,town,designs,other=merge(env,city,preset,[100,0,0],validate=False)
        desired,town,bindings,_=proposal(self.scene,merged,town,other,target)
        archived=next(a['source']['strokes'] for a in desired.data['grounds'][copied['ground_id']]['applications'].values())
        self.assertEqual(1,len(archived));self.assertEqual(merged.data['strokes'][-1],archived[0])
        self.import_commit(desired,town,designs,bindings);validate_links(self.scene,desired)
        self.assertEqual(merged.data['sites'],desired.data['sites']);self.assertEqual(merged.data['roads'],desired.data['roads']);self.assertEqual(merged.data['vegetation'],desired.data['vegetation'])
        self.assertEqual(original,source_evidence(self.scene,source));self.assertIsNotNone(target.data.attributes.get('future_weight'))
        # A brush outside the protected application is still an explicit independent edit.
        outside=height_stroke(desired,copied['ground_id'],[128,28,0],2,.2)
        self.publish({'environment':outside,'city':town});validate_links(self.scene,outside)

    def test_apply_target_frozen_contact_and_other_village_plot_conflicts_block(self):
        from building_creator.core.values import new_id
        source,original,target,gid,merged,town,designs,vid=self.setup_application()
        frame=merged.data['grounds'][gid]['frame_id'];owner=merged.building_id
        rows={'GRASS':[[100,0,-2,1,0,0,1]],'TREE':[],'SHRUB':[],'ROCK':[]}
        vegetation=merged.edited(lambda d:d['vegetation'].__setitem__(gid,{'owner_id':owner,'frame_id':frame,'density':.035,'seed':42,'resource_version':4,'layout_version':3,'mix':[.12,.23,.53,.12],'exclusions':[],'frozen_points':rows,'layout_hash':digest(rows)}))
        with self.assertRaisesRegex(ValueError,'식생'):proposal(self.scene,vegetation,town,vid,target)
        # A protected existing plot cannot be silently raised from -2 to 0.
        other=new_id('site')
        conflict=merged.edited(lambda d:d['sites'].__setitem__(other,{'ground_id':gid,'owner_id':owner,'frame_id':frame,'polygon':[[98,-2],[102,-2],[102,2],[98,2]],'height':-2,'blend':1,'locked':True}))
        with self.assertRaises(ValueError):proposal(self.scene,conflict,town,vid,target)


if __name__=='__main__':
    names=[n for n in dir(TerrainApplicationTests) if n.startswith('test_apply_')]
    suite=unittest.TestSuite(TerrainApplicationTests(n) for n in names)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise RuntimeError('Terrain application tests failed')
