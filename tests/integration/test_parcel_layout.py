"""Actual preset files, ordinary sources/sites, atomic auto-layout and native edits."""
from pathlib import Path
import sys,time,tempfile,unittest
from copy import deepcopy
from threading import Event
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy
from test_parcel_topology import TopologyIntegrationTests
from test_ground_modes import drain,inventory
from building_creator.blender import runtime,parcel_layout
from building_creator.blender.persistence import presets
from building_creator.blender.village_runtime import commit_steps
from building_creator.blender.adapters.environment import load_environment,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene,root_for
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.application.commands.designs import capture_preset
from building_creator.application.commands.parcels import edit,shape
from building_creator.application.commands.village import group_existing
from building_creator.core.city import CityDocument
from building_creator.core.parcel_layout import KEY
from building_creator.core.values import new_id
from building_creator.generators.environment import hillside
from building_creator.profiles.authoring import create_blueprint
from building_creator.validation.reconciliation import reconcile


class LayoutIntegrationTests(TopologyIntegrationTests):
    def setUp(self):
        super().setUp()
        self.library=tempfile.TemporaryDirectory(prefix='bc-layout-test-')
        library_root=Path(self.library.name)/'presets';library_root.mkdir()
        self.directory_patch=patch.object(presets,'directory',lambda:library_root);self.directory_patch.start()
    def tearDown(self):
        from building_creator.operators.parcel_layout import cancel_all
        from building_creator.blender import thumbnail_jobs
        cancel_all();thumbnail_jobs.cancel_all();self.directory_patch.stop();self.library.cleanup();super().tearDown()
    def setup_layout(self,frontage=False):
        e=hillside(size=64,road=False);g=next(iter(e.data['grounds']))
        e=e.edited(lambda d:(d['vegetation'].clear(),d['grounds'][g].update(slope=[0,0],amplitude=0)))
        e,c,v=group_existing(e,CityDocument(),'Layout owner',pivot=[0,0,0]);r=next(iter(e.data['regions']))
        if frontage:
            from building_creator.application.commands.road_frontage import propose
            road=new_id('road');e=e.edited(lambda d:d['roads'].__setitem__(road,{'ground_id':g,'owner_id':v,'frame_id':d['grounds'][g]['frame_id'],'points':[[-30,-15,0],[30,-15,0]],'width':4,'sidewalk':1}))
            e,c,report=propose(e,c,r,road,width=26,depth=25,offset=2,count=2,gap=2,entry_angle=10)
            self.assertFalse(any(x['reasons'] for x in report))
        else:
            for x in (-15,15):e,c,report=edit(e,c,r,None,'CREATE',points=shape('RECTANGLE',[x,3],26,26,26,0))
        with runtime.MutationGuard():drain(commit_steps(self.scene,None,e,None,c))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_layout_selection(action='ALL'))
        self.paths=[]
        for i in range(2):
            bp=create_blueprint('HOUSE',parameters={'site.width':6+i,'site.depth':5,'building.floor_count':1+i,'facade.bays':1,'vegetation.count':0})
            doc=bp.to_dict();doc['extensions']['future.layout.test']={'keep':[1,{'x':True}]}
            from building_creator.core.blueprint.model import BuildingBlueprint
            path=presets.save(capture_preset(BuildingBlueprint(doc),f'Layout house {i}'));self.paths.append(path)
        parcel_layout.add_presets(self.scene,[{'key':'preset:'+p.name,'path':str(p),'name':'House '+str(i)} for i,p in enumerate(self.paths)])
        self.scene.bc_environment.layout_presets[1].weight=0
        return e,c,list(e.data['parcels']),g,v
    def auto_proposal(self):return drain(parcel_layout.proposal_steps(self.scene))
    def auto_publish(self,p,**kwargs):
        with runtime.MutationGuard():return drain(commit_steps(self.scene,load_environment(self.scene),p['environment'],load_city(self.scene),p['city'],p['blueprints'],input_validator=p['validate'],**kwargs))
    def auto_health(self):
        self.health();e,c=load_environment(self.scene),load_city(self.scene)
        self.assertEqual([],reconcile(c.plan(e.data['frames']),CityAdapter(self.scene).bindings(c.building_id)))
        for bid in c.data['designs']:
            self.assertEqual([],reconcile(load_plan(bid),BlenderExecutionAdapter(source_scene(bid)).bindings(bid)))
    def test_layout_portable_user_asset_preset_and_failed_publication(self):
        from test_assets_sdk import asset_document
        from test_village_asset_records import mesh
        from building_creator.application.commands import village_assets
        self.setup_layout()
        bp=create_blueprint('HOUSE',parameters={'site.width':6,'site.depth':5,'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        cid=next(k for k,v in bp.to_dict()['components'].items() if 'WINDOW' in v['semantic'])
        asset=asset_document();asset['semantic']=bp.to_dict()['components'][cid]['semantic']
        binding={'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}
        bp=bp.edited(lambda d:d['asset_bindings'].update({cid:binding}))
        portable=village_assets.attach(bp,[village_assets.record(asset,mesh())],{cid:binding})
        path=presets.save(capture_preset(portable,'Portable asset house'))
        self.scene.bc_environment.layout_presets[0].key='preset:'+path.name
        old=self.state();resources=inventory();physical=self.physical()
        p=self.auto_proposal();self.assertFalse(p['blocked'],p['report'])
        def fail(phase):
            if phase=='PRECOMMIT':raise RuntimeError('portable layout fault')
        with self.assertRaisesRegex(Exception,'portable layout fault'):self.auto_publish(p,fault=fail)
        self.assertEqual(old,self.state());self.assertEqual(resources,inventory());self.assertEqual(physical,self.physical())
        self.auto_publish(p);self.auto_health()
        city=load_city(self.scene);self.assertEqual(2,len(city.data['placements']))
        for bid in city.data['designs']:
            actual=load_blueprint(bid).to_dict();self.assertEqual(portable.to_dict()['extensions'][village_assets.KEY],actual['extensions'][village_assets.KEY])
            self.assertTrue(any(part.geometry_value('asset_binding') for part in load_plan(bid).components))

    def test_layout_missing_user_asset_copy_is_explicitly_blocked(self):
        from test_assets_sdk import asset_document
        self.setup_layout()
        bp=create_blueprint('HOUSE',parameters={'site.width':6,'site.depth':5,'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        cid=next(k for k,v in bp.to_dict()['components'].items() if 'WINDOW' in v['semantic']);asset=asset_document()
        binding={'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}
        bp=bp.edited(lambda d:d['asset_bindings'].update({cid:binding}))
        path=presets.save(capture_preset(bp,'Missing asset house'));self.scene.bc_environment.layout_presets[0].key='preset:'+path.name
        before=self.state();resources=inventory();p=self.auto_proposal()
        self.assertTrue(p['blocked']);self.assertTrue(any('독립 복사' in reason for row in p['report'] for reason in row['reasons']))
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory())

    def test_layout_portable_static_material_uses_existing_operator(self):
        from test_assets_sdk import asset_document
        from test_village_asset_records import mesh
        from building_creator.application.commands import village_assets,material_resources
        from building_creator.blender.material_resources import capture as capture_material
        from building_creator.operators.parcel_layout import _drafts
        self.setup_layout()
        bp=create_blueprint('HOUSE',parameters={'site.width':6,'site.depth':5,'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        cid=next(k for k,v in bp.to_dict()['components'].items() if 'WINDOW' in v['semantic'])
        material=bpy.data.materials.new('Original portable layout material');material.use_nodes=True
        record=capture_material(material);asset=asset_document();asset['semantic']=bp.to_dict()['components'][cid]['semantic']
        asset['compatibility']['required_capabilities']=[material_resources.CAPABILITY]
        asset['extensions'][material_resources.ASSET_KEY]={record['sha256']:record}
        geometry=mesh();geometry['material_resources']={'user role':record['sha256']}
        binding={'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}
        bp=bp.edited(lambda d:d['asset_bindings'].update({cid:binding}))
        portable=village_assets.attach(bp,[village_assets.record(asset,geometry)],{cid:binding})
        path=presets.save(capture_preset(portable,'Portable material house'))
        self.scene.bc_environment.layout_presets[0].key='preset:'+path.name
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_layout(action='PREVIEW'),self.scene.bc_environment.message)
        p=_drafts[self.scene.as_pointer()];self.assertFalse(p['blocked'],p['report'])
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_layout(action='APPLY'),self.scene.bc_environment.message)
        self.auto_health();self.assertEqual(record,capture_material(material))
        for bid in load_city(self.scene).data['designs']:
            self.assertEqual(portable.to_dict()['extensions'][village_assets.KEY],load_blueprint(bid).to_dict()['extensions'][village_assets.KEY])
            self.assertTrue(any(part.geometry_value('material_resources') for part in load_plan(bid).components))

    def test_layout_surface_image_missing_or_changed_is_blocked(self):
        self.setup_layout();path=Path(self.library.name)/'wall.png'
        bp=create_blueprint('HOUSE',parameters={'site.width':6,'site.depth':5,'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        bp=bp.edited(lambda d:d['parameters'].update({'material.surface_version':2,'material.wall_texture':'IMAGE','material.texture_color_image':str(path)}))
        preset=presets.save(capture_preset(bp,'Image surface house'));self.scene.bc_environment.layout_presets[0].key='preset:'+preset.name
        before=self.state();resources=inventory();missing=self.auto_proposal()
        self.assertTrue(missing['blocked']);self.assertTrue(any('원본 이미지' in reason for row in missing['report'] for reason in row['reasons']))
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        image=bpy.data.images.new('Layout original image',width=2,height=2)
        image.pixels=[.2,.4,.6,1.]*4;image.filepath_raw=str(path);image.file_format='PNG';image.save();bpy.data.images.remove(image)
        original=path.read_bytes();p=self.auto_proposal();self.assertFalse(p['blocked'],p['report'])
        resources=inventory();path.write_bytes(original+b'changed')
        with self.assertRaisesRegex(ValueError,'이미지 원본이 변경'):p['validate']()
        with self.assertRaises(Exception):self.auto_publish(p)
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        path.write_bytes(original);self.auto_publish(p);self.auto_health();self.assertEqual(original,path.read_bytes())
        for bid in load_city(self.scene).data['designs']:
            self.assertEqual(str(path),load_blueprint(bid).parameters['material.texture_color_image'])

    def test_layout_portable_image_preset_publishes_and_rolls_back(self):
        from building_creator.operators.presets import save_design
        from building_creator.blender import city_catalog,thumbnail_jobs
        from building_creator.operators.parcel_layout import _drafts
        self.setup_layout();original=Path(self.library.name)/'portable.png'
        image=bpy.data.images.new('Original portable preset image',width=2,height=2)
        image.pixels=[.3,.5,.7,1.]*4;image.filepath_raw=str(original);image.file_format='PNG';image.save();bpy.data.images.remove(image)
        source_bytes=original.read_bytes()
        bp=create_blueprint('HOUSE',parameters={'site.width':6,'site.depth':5,'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        bp=bp.edited(lambda d:d['parameters'].update({'material.surface_version':2,'material.wall_texture':'IMAGE','material.texture_color_image':str(original)}))
        with patch.object(thumbnail_jobs,'preset'):
            path=save_design(bp,'Portable image house',include_textures=True)
        preset=presets.read(path);self.assertEqual('1.1.0',preset['version'])
        original.rename(original.with_suffix('.retained'));self.scene.bc_environment.layout_presets[0].key='preset:'+path.name
        entry=city_catalog.entries(self.scene,True)['preset:'+path.name];self.assertEqual([],entry['missing'])
        before=self.state();resources=inventory()
        from types import SimpleNamespace
        from building_creator.blender.preset_browser_index import activate
        with self.assertRaisesRegex(RuntimeError,'Select an editable building'):activate(SimpleNamespace(mode='DESIGN'),entry,bpy.context)
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_layout(action='PREVIEW'),self.scene.bc_environment.message)
        p=_drafts[self.scene.as_pointer()];self.assertFalse(p['blocked'],p['report']);self.assertEqual(1,len(p['texture_packages']))
        target=Path(p['texture_packages'][0]['root']);self.assertFalse(target.exists())
        def fail(phase):
            if phase=='PRECOMMIT':raise RuntimeError('portable image layout failure')
        with self.assertRaisesRegex(Exception,'portable image layout failure'):self.auto_publish(p,texture_package=p['texture_packages'],fault=fail)
        self.assertFalse(target.exists());self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_layout(action='APPLY'),self.scene.bc_environment.message)
        self.auto_health();copied=next(target.iterdir());self.assertEqual(source_bytes,copied.read_bytes())
        for bid in load_city(self.scene).data['designs']:
            self.assertEqual(str(copied),load_blueprint(bid).parameters['material.texture_color_image'])
        self.assertEqual(source_bytes,original.with_suffix('.retained').read_bytes())

    def test_city_prepare_portable_image_preset_and_failure_rollback(self):
        from types import SimpleNamespace
        from building_creator.operators.presets import save_design
        from building_creator.blender import city_catalog,thumbnail_jobs
        from building_creator.operators.city_jobs import _active
        self.setup_layout();original=Path(self.library.name)/'city-portable.png'
        image=bpy.data.images.new('Original city preset image',width=2,height=2)
        image.pixels=[.1,.3,.5,1.]*4;image.filepath_raw=str(original);image.file_format='PNG';image.save();bpy.data.images.remove(image)
        source_bytes=original.read_bytes()
        bp=create_blueprint('HOUSE',parameters={'site.width':6,'site.depth':5,'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        bp=bp.edited(lambda d:d['parameters'].update({'material.surface_version':2,'material.wall_texture':'IMAGE','material.texture_color_image':str(original)}))
        with patch.object(thumbnail_jobs,'preset'):path=save_design(bp,'Portable city house',include_textures=True)
        original.rename(original.with_suffix('.retained'));key='preset:'+path.name;city_catalog.entries(self.scene,True)
        before=self.state();resources=inventory();roots=[]
        def drive():
            deadline=time.monotonic()+30
            while _active:
                op=next(iter(_active));op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer));time.sleep(.001)
                if time.monotonic()>deadline:raise TimeoutError('Portable city prepare')
        apply=BlenderExecutionAdapter.apply
        def fail(adapter,change,context):
            result=apply(adapter,change,context);raise RuntimeError('portable city publication fault')
        with patch.object(thumbnail_jobs,'design'),patch.object(BlenderExecutionAdapter,'apply',fail):
            self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.city_prepare(mode='PRESET',catalog_key=key));drive()
        self.assertIn('portable city publication fault',self.scene.bc_city.message)
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        from building_creator.blender.persistence.village_textures import PresetPublication
        folder=Path(bpy.utils.user_resource('CONFIG',path=PresetPublication.directory))
        self.assertFalse(folder.exists() and any(folder.iterdir()))
        with patch.object(thumbnail_jobs,'design'):
            self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.city_prepare(mode='PRESET',catalog_key=key));drive()
        bid=self.scene.bc_city.catalog;self.assertIn(bid,load_city(self.scene).data['designs'])
        copied=Path(load_blueprint(bid).parameters['material.texture_color_image'])
        self.assertEqual(source_bytes,copied.read_bytes());self.assertEqual(source_bytes,original.with_suffix('.retained').read_bytes())
        self.assertEqual([],reconcile(load_plan(bid),BlenderExecutionAdapter(source_scene(bid)).bindings(bid)))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(action='PLACE',design_id=bid,position=(0,-23,0)),self.scene.bc_city.message)
        self.assertTrue(any(p['design_id']==bid for p in load_city(self.scene).data['placements'].values()))
        self.assertEqual(source_bytes,copied.read_bytes());self.auto_health()

    def test_layout_two_portable_image_presets_roll_back_together(self):
        from building_creator.operators.presets import save_design
        from building_creator.blender import thumbnail_jobs
        from building_creator.core.parcel_layout import choose,random_key
        self.setup_layout();paths=[];contents=[]
        for index in range(2):
            image_path=Path(self.library.name)/('image-'+str(index)+'.png');image=bpy.data.images.new('Portable '+str(index),width=2,height=2)
            image.pixels=[.1+index*.4,.2,.3,1.]*4;image.filepath_raw=str(image_path);image.file_format='PNG';image.save();bpy.data.images.remove(image)
            contents.append(image_path.read_bytes())
            bp=create_blueprint('HOUSE',parameters={'site.width':6,'site.depth':5,'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
            bp=bp.edited(lambda d:d['parameters'].update({'material.surface_version':2,'material.wall_texture':'IMAGE','material.texture_color_image':str(image_path)}))
            with patch.object(thumbnail_jobs,'preset'):paths.append(save_design(bp,'Portable '+str(index),include_textures=True))
            image_path.rename(image_path.with_suffix('.retained'))
        settings=self.scene.bc_environment
        for index,path in enumerate(paths):settings.layout_presets[index].key='preset:'+path.name;settings.layout_presets[index].weight=1
        choices=[{'key':'preset:'+path.name,'name':str(index),'weight':1} for index,path in enumerate(paths)]
        parcels=load_environment(self.scene).data['parcels']
        for seed in range(1000):
            if len({choose(choices,seed,random_key(parcel))['key'] for parcel in parcels.values()})==2:break
        else:self.fail('No deterministic seed selected both explicit presets')
        settings.layout_seed=seed;p=self.auto_proposal();self.assertFalse(p['blocked'],p['report']);self.assertEqual(2,len(p['texture_packages']))
        roots=[Path(v['root']) for v in p['texture_packages']];before=self.state();ids=inventory();seen=[]
        def fail(phase):
            if phase=='TEXTURE':
                seen.append(phase)
                if len(seen)==2:raise RuntimeError('second portable image failure')
        with self.assertRaisesRegex(Exception,'second portable image failure'):self.auto_publish(p,texture_package=p['texture_packages'],fault=fail)
        self.assertEqual(2,len(seen));self.assertTrue(all(not root.exists() for root in roots));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        self.auto_publish(p,texture_package=p['texture_packages']);self.auto_health()
        copied=[next(root.iterdir()).read_bytes() for root in roots];self.assertCountEqual(contents,copied)
    def test_layout_preview_cancel_stable_ids_real_sources_and_occupied_repeat(self):
        e,c,ids,g,v=self.setup_layout();before=self.state();resources=inventory();physical=self.physical()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_layout(action='PREVIEW'),self.scene.bc_environment.message)
        from building_creator.operators.parcel_layout import _drafts
        p=_drafts[self.scene.as_pointer()];self.assertFalse(p['blocked'],p['report']);self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_layout(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        bpy.ops.building_creator.parcel_layout(action='PREVIEW');p=_drafts[self.scene.as_pointer()];expected={r['placement_id'] for r in p['report']}
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_layout(action='APPLY'),self.scene.bc_environment.message)
        env,city=load_environment(self.scene),load_city(self.scene);self.assertEqual(expected,set(city.data['placements']));self.assertEqual(1,len(city.data['designs']))
        self.assertEqual(e.data['parcels'],env.data['parcels']);self.assertEqual(e.data['vegetation'],env.data['vegetation'])
        for ptr,value in physical.items():self.assertEqual(value,self.physical()[ptr])
        for r in p['report']:
            self.assertEqual(r['parcel_id'],env.data['sites'][r['site_id']]['parcel_id']);self.assertEqual(r['site_id'],city.data['placements'][r['placement_id']]['site_id'])
        bp=load_blueprint(next(iter(city.data['designs'])));self.assertEqual({'keep':[1,{'x':True}]},bp.to_dict()['extensions']['future.layout.test']);self.auto_health()
        old=self.state();bpy.ops.building_creator.parcel_layout(action='PREVIEW');self.assertTrue(_drafts[self.scene.as_pointer()]['blocked']);self.assertEqual({'CANCELLED'},bpy.ops.building_creator.parcel_layout(action='APPLY'));self.assertEqual(old,self.state())
    def test_layout_invalid_target_reports_all_no_partial_fallback(self):
        e,c,ids,g,v=self.setup_layout();obj=next(o for o in self.scene.objects if o.name=='parcel:'+ids[0]);obj['bc_locked']=True
        before=self.state();resources=inventory();p=self.auto_proposal();self.assertTrue(p['blocked']);self.assertEqual(2,len(p['report']));self.assertTrue(next(r for r in p['report'] if r['parcel_id']==ids[0])['reasons'])
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        del obj['bc_locked'];obj.data.vertices[0].co.x+=.25;self.scene.view_layers[0].update();self.assertTrue(self.auto_proposal()['blocked'])
    def test_layout_preset_and_inputs_changed_after_preview_block(self):
        self.setup_layout();before=self.state();resources=inventory();p=self.auto_proposal();self.paths[0].write_text(self.paths[0].read_text(encoding='utf8')+' ',encoding='utf8')
        with self.assertRaisesRegex(ValueError,'프리셋'):self.auto_publish(p)
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        bpy.ops.building_creator.parcel_layout(action='PREVIEW');self.scene.bc_environment.layout_seed+=1
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.parcel_layout(action='APPLY'));self.assertEqual(before,self.state())
    def test_layout_failure_before_source_precommit_and_persist_exact_rollback(self):
        self.setup_layout();p=self.auto_proposal();self.assertFalse(p['blocked'],p['report']);before=self.state();resources=inventory();physical=self.physical()
        for phase in ('BEFORE','SOURCE','PRECOMMIT'):
            def fault(at):
                if at==phase:raise RuntimeError('Injected '+phase)
            with self.assertRaisesRegex(Exception,'Injected'):self.auto_publish(p,fault=fault)
            self.assertEqual(before,self.state(),phase);self.assertEqual(resources,inventory(),phase);self.assertEqual(physical,self.physical(),phase)
        persist=EnvironmentAdapter.persist
        def wrong(adapter,*args):persist(adapter,*args);raise RuntimeError('Injected persist')
        with patch.object(EnvironmentAdapter,'persist',wrong),self.assertRaisesRegex(Exception,'Injected'):self.auto_publish(p)
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(physical,self.physical());self.health()
    def test_layout_cancel_after_real_source_and_city_write_cleans_all_resources(self):
        self.setup_layout();p=self.auto_proposal();before=self.state();resources=inventory();physical=self.physical()
        for phase in ('SOURCE','CITY'):
            stop=Event();apply=CityAdapter.apply
            def fault(at):
                if phase=='SOURCE' and at=='SOURCE':stop.set()
            def written(adapter,change,context):
                value=apply(adapter,change,context)
                if phase=='CITY':stop.set()
                return value
            with patch.object(CityAdapter,'apply',written),self.assertRaises(Exception):self.auto_publish(p,fault=fault,cancelled=stop.is_set)
            self.assertTrue(stop.is_set());self.assertEqual(before,self.state(),phase);self.assertEqual(resources,inventory(),phase);self.assertEqual(physical,self.physical(),phase)
    def test_layout_wrong_native_mesh_rejected_by_real_postvalidation(self):
        self.setup_layout();p=self.auto_proposal();before=self.state();resources=inventory();apply=BlenderExecutionAdapter.apply
        def wrong(adapter,change,context):
            result=apply(adapter,change,context)
            if change.after:
                obj=next((o for o in adapter.scene.objects if o.get('bc_component_id')==change.component_id and o.type=='MESH'),None)
                if obj:obj.data.vertices[0].co.x+=.25
            return result
        with patch.object(BlenderExecutionAdapter,'apply',wrong),self.assertRaises(Exception):self.auto_publish(p)
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.health()
    def test_layout_frontage_actual_entry_and_changed_road_reference_block(self):
        e,c,ids,g,v=self.setup_layout(True);p=self.auto_proposal();self.assertFalse(p['blocked'],p['report']);self.auto_publish(p)
        self.assertTrue(all(s['access'] for s in load_environment(self.scene).data['sites'].values()));self.auto_health()
    def test_layout_unchanged_vegetation_is_required_not_silently_relocated(self):
        e,c,ids,g,v=self.setup_layout();p=self.auto_proposal();site=p['environment'].data['sites'][p['report'][0]['site_id']];xy=site['center'][:2] if 'center' in site else p['report'][0]['position'][:2]
        # Supply frozen points using a genuine existing village, then put the
        # proposed protected pad over its vegetation. The runtime must reject it.
        source=hillside(size=64,road=False);veg={g:deepcopy(next(iter(source.data['vegetation'].values())))};frame=e.data['grounds'][g]['frame_id']
        for row in veg.values():row.update(ground_id=g,owner_id=v,frame_id=frame)
        e=e.edited(lambda d:d['vegetation'].update(veg));self.publish({'environment':e,'city':c});old=self.state();p=self.auto_proposal()
        self.assertTrue(p['blocked']);self.assertTrue(any('식생' in reason for r in p['report'] for reason in r['reasons']));self.assertEqual(old,self.state())
    def test_layout_external_link_preview_protects_original_and_rejects_wrong_height(self):
        from building_creator.blender.ground_runtime import link_proposal
        from building_creator.blender.ground_sources import source_evidence
        e,c,ids,g,v=self.setup_layout();obj=self.source(x=0);obj.rotation_euler.z=0;obj.scale=(1,1,1);self.scene.view_layers[0].update();original=source_evidence(self.scene,obj)
        d,t,bindings=link_proposal(self.scene,e,c,v,obj);self.import_commit(d,t,{},bindings)
        self.scene.bc_environment.layout_height=2;p=self.auto_proposal();self.assertTrue(p['blocked']);self.assertTrue(any('높이' in x for r in p['report'] for x in r['reasons']))
        self.scene.bc_environment.layout_height=0;p=self.auto_proposal();self.assertFalse(p['blocked'],p['report']);self.auto_publish(p);self.auto_health();self.assertEqual(original,source_evidence(self.scene,obj))
    def test_layout_ordinary_shared_and_individual_design_edit_path(self):
        from types import SimpleNamespace
        from building_creator.operators.city_jobs import _active
        self.setup_layout();p=self.auto_proposal();self.auto_publish(p);c=load_city(self.scene);pid=next(iter(c.data['placements']));bid=c.data['placements'][pid]['design_id']
        obj=root_for(self.scene,pid);obj.select_set(True);self.scene.view_layers[0].objects.active=obj
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_edit(scope='ALL'));self.assertEqual(bid,self.scene.bc_settings.building_id)
        before_sites=deepcopy(load_environment(self.scene).data['sites']);old_plan=load_plan(bid)
        self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.city_edit(scope='ONE'));deadline=time.monotonic()+30
        while _active:
            op=next(iter(_active));op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer));time.sleep(.001)
            if time.monotonic()>deadline:raise TimeoutError('Individual design fork')
        c=load_city(self.scene);fresh=c.data['placements'][pid]['design_id'];self.assertNotEqual(bid,fresh,self.scene.bc_city.message)
        self.assertEqual(before_sites,load_environment(self.scene).data['sites']);self.auto_health()
        geom=lambda plan:{x.component.get('slot_key'):x.geometry_value('vertices') for x in plan.components}
        self.assertEqual(geom(old_plan),geom(load_plan(fresh)));self.assertEqual(geom(old_plan),geom(load_plan(bid)))

if __name__=='__main__':
    suite=unittest.TestSuite(LayoutIntegrationTests(n) for n in unittest.defaultTestLoader.getTestCaseNames(LayoutIntegrationTests) if n.startswith('test_layout_'))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise RuntimeError('Parcel layout integration failed')
