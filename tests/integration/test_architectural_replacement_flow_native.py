"""Existing explicit Asset replacement -> authored move -> lock/save workflow."""
from pathlib import Path
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch
import time,bpy
from mathutils import Vector,Quaternion
from test_architectural_direct_parts_native import ArchitecturalDirectPartsNative
from building_creator.blender import runtime,thumbnail_jobs
from building_creator.blender.adapters.assets import capture_asset
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.blender.adapters.editing import resolve_edit
from building_creator.blender.property_groups.settings import synchronize
from building_creator.blender.persistence import presets
from building_creator.application.commands.designs import capture_preset,validate_preset
from building_creator.application.services.asset_dimensions import slot_dimensions
from building_creator.profiles.authoring import create_blueprint
from building_creator.operators import jobs


class ArchitecturalReplacementFlowNative(ArchitecturalDirectPartsNative):
    def fixture_for(self,semantic,style):
        bp=create_blueprint('APARTMENT',parameters={'building.style':style,'building.floor_count':2,'vegetation.count':0})
        bp=bp.edited(lambda d:d['extensions'].update({'vendor.direct.fixture':{'future':[1,2,3]}}))
        bp,plan,_=runtime.service(self.scene).generate(bp);synchronize(self.scene.bc_settings,bp)
        cid=next(k for k,c in bp.to_dict()['components'].items() if c['semantic']==semantic);part=next(o for o in self.scene.objects if o.get('bc_component_id')==cid)
        mesh=part.data.copy();before=[tuple(v.co) for v in mesh.vertices]
        bounds=lambda rows:[(min(v[i] for v in rows),max(v[i] for v in rows)) for i in range(3)]
        mesh.vertices[0].co.x+=.004 if mesh.vertices[0].co.x<0 else -.004;mesh.update()
        self.assertNotEqual(before,[tuple(v.co) for v in mesh.vertices]);self.assertEqual(bounds(before),bounds([tuple(v.co) for v in mesh.vertices]))
        source=bpy.data.objects.new('Explicit independent '+semantic,mesh);self.scene.collection.objects.link(source)
        dims=slot_dimensions(bp.component(cid),bp.to_dict());assert dims and min(dims)>0
        compatibility={k:[] for k in ('building_types','architectural_styles','regions','eras','hosts','render_styles','required_capabilities')}
        compatibility['size_range']={'min':[v-.0001 for v in dims],'max':[v+.0001 for v in dims]}
        asset=capture_asset(source,semantic,compatibility=compatibility,thumbnail=False);source.hide_render=True;source.hide_set(True)
        for o in self.scene.objects:o.select_set(False)
        part.select_set(True);self.scene.view_layers[0].objects.active=part;self.scene.bc_settings.asset_target=part;self.scene.bc_settings.asset_choice='NONE'
        return bp,plan,cid,part,source,asset

    def drain(self):
        limit=time.monotonic()+90
        while jobs._active:
            op=next(iter(jobs._active));op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer));time.sleep(.001)
            if time.monotonic()>limit:raise TimeoutError('Part replacement flow did not finish')
        self.assertEqual('SUCCESS',runtime.monitor.recent()[0]['state'])

    def check_replacement(self,semantic,style):
        bp,plan,cid,part,source,asset=self.fixture_for(semantic,style);source_vertices=[tuple(v.co) for v in source.data.vertices];original=[tuple(v.co) for v in part.data.vertices]
        record=asset.to_dict();self.scene.bc_settings.asset_choice=record['asset_id']+'@'+record['version']
        with patch.object(thumbnail_jobs,'design'):
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='ASSIGN_ASSET'));self.drain()
            bp=load_blueprint(bp.building_id);plan=load_plan(bp.building_id)
            self.assertEqual(source_vertices,[tuple(v.co) for v in part.data.vertices]);self.assertNotEqual(original,source_vertices);self.assertEqual(record['asset_id'],bp.to_dict()['asset_bindings'][cid]['asset_id'])
            host=bp.component(bp.component(cid)['host_id']);part.location+=Quaternion(host['transform']['rotation_quaternion'])@Vector((.01,0,0));self.scene.view_layers[0].update()
            bp,plan=resolve_edit(self.scene,part,bp,plan,'ACCEPT',runtime.diagnostics());synchronize(self.scene.bc_settings,bp);accepted=bp.component(cid)
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='COMPONENT_LOCK'));self.drain()
            bp=load_blueprint(bp.building_id);plan=load_plan(bp.building_id);locked=deepcopy(accepted);locked['state']['lock']='LOCKED';self.assertEqual(locked,bp.component(cid))
            root=Path(bpy.app.tempdir)/'direct-replacement-library';path=presets.save(capture_preset(bp,'Direct replacement '+semantic),root);decoded=validate_preset(presets.read(path));self.assertEqual(locked,decoded.component(cid))
            self.assertEqual([],runtime.service(self.scene).health(bp,plan));self.assertEqual(source_vertices,[tuple(v.co) for v in source.data.vertices]);self.assertEqual(source_vertices,[tuple(v.co) for v in part.data.vertices]);self.assertEqual({'future':[1,2,3]},bp.extension('vendor.direct.fixture'))

    def test_explicit_door_replacement_move_lock_save(self):self.check_replacement('OPENING.DOOR.MAIN','SEOUL_LOWRISE')
    def test_explicit_corner_replacement_move_lock_save(self):self.check_replacement('FACADE.CORNER','TOKYO_SHOWA')
    def test_explicit_balcony_replacement_move_lock_save(self):self.check_replacement('EXTERIOR.BALCONY','SEOUL_LOWRISE')
