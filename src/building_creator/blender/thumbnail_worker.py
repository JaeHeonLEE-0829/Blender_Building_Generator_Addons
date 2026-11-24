"""Factory-startup worker: python thumbnail_worker.py -- job.json."""
from pathlib import Path
import sys,json,os,traceback,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import bpy
from mathutils import Vector


def render(scene,objects,path,size=320,look=None,whole_scene=False):
    scene.view_layers[0].update()
    points=[o.matrix_world@Vector(c) for o in objects if o.type=='MESH' and not o.hide_render for c in o.bound_box]
    if not points:raise ValueError('No visible mesh in the design')
    low=Vector(tuple(min(v[i] for v in points) for i in range(3)))
    high=Vector(tuple(max(v[i] for v in points) for i in range(3)))
    centre=(low+high)/2;radius=max((high-low).length/2,.01)
    # Link originals only inside this disposable process; exclude unrelated objects.
    studio=scene if whole_scene else bpy.data.scenes.new('BC Preview studio')
    if not whole_scene:
        for obj in objects:
            if obj.type=='MESH':studio.collection.objects.link(obj)
    studio.render.engine='CYCLES';studio.cycles.samples=12;studio.cycles.use_denoising=True
    studio.cycles.transparent_max_bounces=12
    studio.render.threads_mode='FIXED';studio.render.threads=2
    studio.render.resolution_x=studio.render.resolution_y=size;studio.render.resolution_percentage=100
    studio.render.image_settings.file_format='PNG';studio.render.image_settings.color_mode='RGBA'
    studio.render.film_transparent=look is None;studio.view_settings.view_transform='Standard'
    camera_data=bpy.data.cameras.new('Preview camera');camera=bpy.data.objects.new('Preview camera',camera_data)
    studio.collection.objects.link(camera);studio.camera=camera
    camera.location=centre+Vector((1,-1.5,1)).normalized()*radius*4
    camera.rotation_euler=(centre-camera.location).to_track_quat('-Z','Y').to_euler()
    camera_data.type='ORTHO';camera_data.ortho_scale=radius*2.2;camera_data.clip_end=radius*20
    world=bpy.data.worlds.new('Preview daylight');world.use_nodes=True;studio.world=world
    node=next(n for n in world.node_tree.nodes if n.type=='BACKGROUND')
    node.inputs['Color'].default_value=(.7,.76,.85,1);node.inputs['Strength'].default_value=.8
    light=bpy.data.lights.new('Preview sun','SUN');light.energy=2.2;light.angle=.25
    obj=bpy.data.objects.new('Preview sun',light);studio.collection.objects.link(obj);obj.rotation_euler=(.4,-.5,-.3)
    if look is not None:
        # The calibration objects are fixed. Replace only this factory studio's
        # default light/world with the actual authoritative lighting plan.
        bpy.data.objects.remove(obj,do_unlink=True);bpy.data.lights.remove(light);studio.world=None;bpy.data.worlds.remove(world)
        from building_creator.core.contracts.generation import PlanDiffService
        from building_creator.application.services.transaction import BuildingTransaction
        from building_creator.application.services.diagnostics import Diagnostics
        from building_creator.blender.adapters.scene_look import SceneLookAdapter
        plan=look.plan();d=Diagnostics();BuildingTransaction(SceneLookAdapter(studio),d).execute(look,None,plan,PlanDiffService().diff(None,plan),d.operation())
    temporary=path.with_name(path.stem+'.render.png');studio.render.filepath=str(temporary)
    bpy.ops.render.render(write_still=True,scene=studio.name)
    from building_creator.blender.adapters.thumbnails import _remove_volatile_png_metadata
    _remove_volatile_png_metadata(temporary);os.replace(temporary,path)


def main(job):
    output=Path(job['output']);error=output.with_suffix('.error.json')
    if error.exists():error.unlink()
    try:
        if 'village_preset' in job:
            from building_creator.core.environment import REGIONS
            all_regions=set(REGIONS)-{'RESIDENTIAL'}
            if 'development_regions' in job:
                development=job['development_regions']
                if not isinstance(development,list) or any(type(k) is not str or k not in all_regions for k in development):raise ValueError('썸네일의 명시적 개발 환경 범위가 잘못됐습니다.')
            else:
                development=sorted(all_regions)
            import building_creator
            building_creator.register()
            from building_creator.blender.persistence.villages import read
            from building_creator.core.environment import EnvironmentDocument
            from building_creator.core.city import CityDocument
            from building_creator.core.blueprint.model import BuildingBlueprint
            from building_creator.blender.village_runtime import commit_steps
            preset,_=read(job['village_preset'],job['preset_sha256']);p=preset['payload'];e,c=EnvironmentDocument(p['environment']),CityDocument(p['city'])
            designs={bid:BuildingBlueprint(v) for bid,v in p['blueprints'].items() if bid in c.data['designs']}
            from contextlib import ExitStack
            from building_creator.blender import environment_runtime
            previous=environment_runtime._development_regions
            try:
                environment_runtime._development_regions=frozenset(development)
                with ExitStack() as sources:
                    if 'texture_resources' in p:
                        from building_creator.blender.persistence.village_textures import thumbnail_inputs
                        designs=sources.enter_context(thumbnail_inputs(designs,p['texture_resources'],allow_unused=bool(set(p['blueprints'])-set(c.data['designs']))))
                    scene=bpy.data.scenes.new('Village preview source');bpy.context.window.scene=scene
                    for _ in commit_steps(scene,None,e,None,c,designs):pass
                    render(scene,list(scene.objects),output,whole_scene=True)
            finally:environment_runtime._development_regions=previous
            return
        elif 'lighting_preset' in job:
            from building_creator.core.lighting_presets import LightingPreset
            from building_creator.core.scene_look import SceneLookDocument
            from building_creator.core.values import stable_id
            raw=Path(job['lighting_preset']).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=job['preset_sha256']:raise ValueError('조명 썸네일 입력 스냅샷이 변경됐습니다.')
            preset=LightingPreset.loads(raw.decode('utf8'))
            if preset.read_only:raise ValueError('새 조명 프리셋은 읽기 전용입니다.')
            document=SceneLookDocument(preset.data['look'])
            if document.data['lighting']['hdri']:
                h=hashlib.sha256()
                with Path(job['hdri_source']).open('rb') as src,Path(job['hdri_copy']).open('xb') as dst:
                    for data in iter(lambda:src.read(1024*1024),b''):dst.write(data);h.update(data)
                if h.hexdigest()!=document.data['lighting']['hdri_source']['sha256']:raise ValueError('복사 중 HDRI 원본이 변경됐습니다.')
                document=document.controls({'hdri':job['hdri_copy']})
            document=document.edited(lambda d:d.update(look_id=stable_id('look','thumbnail',job['hash'])))
            scene=bpy.data.scenes.new('Lighting calibration source');bpy.context.window.scene=scene
            bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,location=(0,0,1));sphere=bpy.context.object
            bpy.ops.mesh.primitive_plane_add(size=5);plane=bpy.context.object
            material=bpy.data.materials.new('Lighting neutral reference');material.use_nodes=True;bsdf=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED');bsdf.inputs['Base Color'].default_value=(.4,.4,.4,1);bsdf.inputs['Roughness'].default_value=.3
            sphere.data.materials.append(material);plane.data.materials.append(material);render(scene,[sphere,plane],output,look=document);return
        elif 'source' in job:
            bpy.ops.wm.open_mainfile(filepath=job['source'])
            scene=bpy.data.scenes[job['scene']]
            objects=[o for o in scene.objects if o.get('bc_building_id')==job['design_id']]
        else:
            from building_creator.blender.persistence.presets import decode
            from building_creator.application.commands.designs import validate_preset
            from building_creator.application.services.building import BuildingService
            from building_creator.application.services.diagnostics import Diagnostics
            from building_creator.blender.adapters.execution import BlenderExecutionAdapter
            scene=bpy.data.scenes.new('Preset preview source')
            data=Path(job['preset']).read_bytes()
            if hashlib.sha256(data).hexdigest()!=job.get('preset_sha256'):raise ValueError('프리셋 썸네일 입력 스냅샷이 변경됐습니다.')
            preset=decode(data.decode('utf8'));bp=validate_preset(preset)
            if preset.get('texture_resources'):
                from building_creator.blender.persistence.village_textures import thumbnail_inputs
                with thumbnail_inputs({bp.building_id:bp},preset['texture_resources']) as resolved:
                    BuildingService(BlenderExecutionAdapter(scene),Diagnostics()).generate(resolved[bp.building_id])
                    render(scene,list(scene.objects),output)
                return
            BuildingService(BlenderExecutionAdapter(scene),Diagnostics()).generate(bp)
            objects=list(scene.objects)
        render(scene,objects,output)
    except Exception as exc:
        error.write_text(json.dumps({'error':str(exc)}),encoding='utf8');traceback.print_exc();raise


if __name__=='__main__':
    status=1
    try:
        index=sys.argv.index('--')+1;jobfile=Path(sys.argv[index]);data=jobfile.read_bytes()
        if len(sys.argv)<=index+1 or hashlib.sha256(data).hexdigest()!=sys.argv[index+1]:raise ValueError('썸네일 작업 입력이 변경됐습니다.')
        job=json.loads(data.decode('utf8'));main(job);status=0
    except BaseException:traceback.print_exc()
    finally:
        # Parent owns exact scratch paths and cancellation cleanup. Avoid
        # Blender's normal quit/recovery writer and the user's global Temp.
        sys.stdout.flush();sys.stderr.flush();os._exit(status)
