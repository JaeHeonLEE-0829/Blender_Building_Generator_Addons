"""Factory-process separated render capture; never runs in a user's scene.

Only a checksum-bound snapshot and plain selectors cross the process boundary.
The caller owns process cancellation and the private directory. This worker
never writes a user file, preferences or global recovery file.
"""
from pathlib import Path
import hashlib,json,os,sys,time,traceback
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.dont_write_bytecode=True


def _memory():
    """Observational process counters only; never part of SceneLook/graphs."""
    if os.name=='nt':
        import ctypes
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_=[('cb',wintypes.DWORD),('faults',wintypes.DWORD),*[(k,ctypes.c_size_t) for k in ('peak','working','quota_peak_paged','quota_paged','quota_peak_nonpaged','quota_nonpaged','pagefile','peak_pagefile','private')]]
        counters=Counters();counters.cb=ctypes.sizeof(counters);read=ctypes.WinDLL('psapi',use_last_error=True).GetProcessMemoryInfo;read.argtypes=(wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD);read.restype=wintypes.BOOL
        if not read(ctypes.c_void_p(-1),ctypes.byref(counters),counters.cb):raise OSError(ctypes.get_last_error(),'Cannot read capture process memory counters')
        return {'working_set_bytes':counters.working,'peak_working_set_bytes':counters.peak,'private_bytes':counters.private,'gpu_vram_measured':False}
    import resource
    peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {'peak_working_set_bytes':int(peak if sys.platform=='darwin' else peak*1024),'gpu_vram_measured':False}


def _opaque_material(material):
    from building_creator.blender.compositor_materials import opaque_material
    return opaque_material(material)


def _probe_material(material,color):
    from building_creator.blender.compositor_materials import port
    _opaque_material(material);copy=material.copy();nodes=copy.node_tree.nodes;links=copy.node_tree.links
    output=next(n for n in nodes if n.type=='OUTPUT_MATERIAL' and n.is_active_output);original=port(output,'Surface').links[0].from_socket
    path=nodes.new('ShaderNodeLightPath');emission=nodes.new('ShaderNodeEmission');emission.inputs['Color'].default_value=(*color,1.);emission.inputs['Strength'].default_value=1.
    mix=nodes.new('ShaderNodeMixShader');links.new(path.outputs['Is Camera Ray'],mix.inputs[0]);links.new(original,mix.inputs[1]);links.new(emission.outputs[0],mix.inputs[2]);links.new(mix.outputs[0],port(output,'Surface'));return copy


def _probe_world(world,color):
    import bpy
    copy=world.copy() if world else bpy.data.worlds.new('Probe unlit world');copy.use_nodes=True;nodes,links=copy.node_tree.nodes,copy.node_tree.links
    outputs=[n for n in nodes if n.type=='OUTPUT_WORLD' and n.is_active_output]
    if len(outputs)!=1:raise ValueError('실제 World 출력을 명시하세요.')
    output=outputs[0]
    if output.inputs['Volume'].is_linked:raise ValueError('환경 World 볼륨의 투과 분리는 후속 구현입니다.')
    original=output.inputs['Surface'].links[0].from_socket if output.inputs['Surface'].is_linked else None
    if original is None:
        dark=nodes.new('ShaderNodeBackground');dark.inputs['Strength'].default_value=0.;original=dark.outputs[0]
    path=nodes.new('ShaderNodeLightPath');bg=nodes.new('ShaderNodeBackground');bg.inputs['Color'].default_value=(*color,1.);bg.inputs['Strength'].default_value=1.
    mix=nodes.new('ShaderNodeMixShader');links.new(path.outputs['Is Camera Ray'],mix.inputs[0]);links.new(original,mix.inputs[1]);links.new(bg.outputs[0],mix.inputs[2]);links.new(mix.outputs[0],output.inputs['Surface']);return copy


def _check_vfx(objects):
    # Image-space transmittance cannot reproduce a spatially refracted
    # background. Never silently approximate glass with plain alpha.
    from building_creator.blender.compositor_sources import material_references
    for mat in material_references(objects):
            if not mat.use_nodes:continue
            todo=[mat.node_tree];seen=set()
            while todo:
                tree=todo.pop()
                if tree.as_pointer() in seen:continue
                seen.add(tree.as_pointer())
                for n in tree.nodes:
                    if n.type in ('BSDF_GLASS','BSDF_REFRACTION') or n.type=='BSDF_PRINCIPLED' and (n.inputs['Transmission Weight'].is_linked or n.inputs['Transmission Weight'].default_value!=0.):
                        raise ValueError('선택 VFX의 굴절 배경 대응은 후속 구현입니다: '+mat.name)
                    if getattr(n,'node_tree',None):todo.append(n.node_tree)


def capture_tail(scene,selectors,directory):
    """Capture actual foreign Render Layers before any main-scene probing."""
    import bpy
    from building_creator.blender.compositor_tail import node_at,original
    from building_creator.core.compositor_plates import header
    result=[];timings=[];rendered={};size=[scene.render.resolution_x*scene.render.resolution_percentage//100,scene.render.resolution_y*scene.render.resolution_percentage//100]
    for item in selectors:
        _,node=node_at(original(scene)[0],item['node_path']);source=node.scene
        if node.bl_idname!='CompositorNodeRLayers' or source is None or source==scene or source.name_full!=item['scene'] or node.layer!=item['layer'] or [s.identifier for s in node.outputs if s.is_linked]!=item['channels']:raise ValueError('스냅샷의 보조 장면·레이어·출력 연결이 다릅니다.')
        layer=source.view_layers.get(item['layer'])
        if layer is None or not layer.use or source.camera is None:raise ValueError('보조 장면의 실제 카메라·레이어가 필요합니다.')
        actual_size=[source.render.resolution_x*source.render.resolution_percentage//100,source.render.resolution_y*source.render.resolution_percentage//100]
        if actual_size!=size or source.render.use_border or source.render.use_multiview or [source.frame_current,source.frame_subframe]!=[scene.frame_current,scene.frame_subframe]:raise ValueError('보조 장면의 렌더 영역·프레임이 다릅니다. 자동 확대·프레임 대체하지 않습니다.')
        key=(source.as_pointer(),layer.name)
        if key not in rendered:
            path=Path(directory)/('tail-'+str(len(rendered))+'.exr')
            if path.exists():raise ValueError('기존 보조 캡처 파일을 덮어쓰지 않습니다.')
            for current in source.view_layers:current.use=current==layer
            source.render.use_compositing=False;source.render.use_sequencer=False
            fmt=source.render.image_settings;fmt.media_type='MULTI_LAYER_IMAGE';fmt.file_format='OPEN_EXR_MULTILAYER';fmt.color_depth='32';fmt.color_mode='RGBA';fmt.exr_codec='ZIP';source.render.filepath=str(path)
            memory=_memory();wall=time.perf_counter();cpu=time.process_time();bpy.ops.render.render(write_still=True,scene=source.name,layer=layer.name)
            timings.append({'phase':'TAIL_RENDER_LAYER','wall_seconds':time.perf_counter()-wall,'cpu_seconds':time.process_time()-cpu,'memory_before':memory,'memory_after':_memory(),'node_path':item['node_path']})
            data=path.read_bytes()
            if header(data)['size']!=size:raise ValueError('보조 캡처의 실제 EXR 영역이 다릅니다.')
            rendered[key]={'file':path.name,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'size':size}
        result.append({**item,**rendered[key]})
    return result,timings


def _capture_visible_plates(scene, vfx_objects, render, passes):
    """Share an EXR only when object visibility and film coverage are identical."""
    transparent = scene.render.film_transparent
    visible_vfx = [obj for obj in vfx_objects if not obj.hide_render]

    def capture_pair(image, coverage):
        render(image)
        if transparent:
            passes[coverage] = passes[image].copy()
        else:
            scene.render.film_transparent = True
            try:
                render(coverage)
            finally:
                scene.render.film_transparent = False

    capture_pair('FULL', 'FULL_COVERAGE')
    if not visible_vfx:
        passes['BACKGROUND'] = passes['FULL'].copy()
        passes['BG_COVERAGE'] = passes['FULL_COVERAGE'].copy()
        return
    try:
        for obj in visible_vfx:
            obj.hide_render = True
        capture_pair('BACKGROUND', 'BG_COVERAGE')
    finally:
        for obj in visible_vfx:
            obj.hide_render = False


def capture(scene,collection,layer_name,directory,*,background_response_ev=None):
    """Render in this disposable process, with original quality settings."""
    import bpy
    directory=Path(directory);directory.mkdir(exist_ok=True)
    if scene.render.engine not in ('BLENDER_EEVEE','CYCLES'):raise ValueError('분리 캡처는 명시된 Eevee/Cycles 엔진을 사용합니다.')
    if scene.camera is None:raise ValueError('분리 캡처에는 실제 장면 카메라가 필요합니다.')
    if scene.render.use_multiview or scene.render.use_border:raise ValueError('다중 뷰/부분 영역 합성 캡처는 후속 구현입니다.')
    layer=scene.view_layers.get(layer_name)
    if layer is None or not layer.use:raise ValueError('명시적 렌더 레이어 참조가 끊어졌습니다.')
    if layer.material_override:raise ValueError('주 장면의 재질 오버라이드 분리 캡처는 명시적 제공자 검증이 필요합니다.')
    for current in scene.view_layers:current.use=current==layer
    from building_creator.blender.compositor_sources import dependencies,material_references,probe_geometry_nodes,modifier_values
    vfx_direct=set(collection.all_objects) if collection else set()
    if not vfx_direct.issubset(set(scene.objects)):raise ValueError('선택 VFX 컬렉션이 이 장면에 속하지 않습니다.')
    vfx=dependencies(vfx_direct);_check_vfx(vfx)
    bg_dependencies=dependencies(o for o in scene.objects if o not in vfx_direct)
    shared=[o for o in vfx&bg_dependencies if o.type in ('MESH','CURVE','SURFACE','FONT')]
    if shared:raise ValueError('배경/VFX가 같은 실제 형상 소스를 공유합니다. 자동 분리/복제하지 않습니다: '+', '.join(sorted(o.name for o in shared)))
    background=[o for o in bg_dependencies if o.type in ('MESH','CURVE','SURFACE','META','FONT')]
    for material in material_references(bg_dependencies):_opaque_material(material)
    originals={}
    modifiers={}
    for obj in background:
        if (not obj.material_slots or any(slot.material is None for slot in obj.material_slots)) and not (obj.type=='MESH' and len(obj.data.polygons)==0):raise ValueError('배경의 모든 실제 표면에 명시적 재질이 필요합니다: '+obj.name)
        for slot in obj.material_slots:
            if slot.material is None:continue
            _opaque_material(slot.material)
        originals[obj]=[slot.material for slot in obj.material_slots]
        for modifier in obj.modifiers:
            if modifier.type=='NODES':modifiers[modifier]=(modifier.node_group,{k:v for k,v in modifier_values(modifier).items() if isinstance(v,bpy.types.Material)})
    # Probes replace camera-visible radiance, retaining original illumination
    # on non-camera rays. A real VFX volume remains in all full/probe renders.
    original_world=scene.world
    if original_world:_probe_world(original_world,(0.,0.,0.)) # validate before any render
    if background_response_ev is not None:
        from building_creator.blender.compositor_background_response import validate as validate_response
        validate_response(material_references(bg_dependencies),original_world,background_response_ev,scene.render.engine)
    scene.use_nodes=False;scene.render.use_compositing=False;scene.render.use_sequencer=False
    layer.use_pass_z=True;layer.use_pass_normal=True;layer.use_pass_emit=True;layer.update_render_passes()
    fmt=scene.render.image_settings;fmt.media_type='MULTI_LAYER_IMAGE';fmt.file_format='OPEN_EXR_MULTILAYER';fmt.color_depth='32';fmt.color_mode='RGBA';fmt.exr_codec='ZIP'
    size=[scene.render.resolution_x*scene.render.resolution_percentage//100,scene.render.resolution_y*scene.render.resolution_percentage//100]
    if min(size)<=0:raise ValueError('유효한 출력 크기가 필요합니다.')
    result={'capture_version':'1.1.0','engine':scene.render.engine,'frame':scene.frame_current,'subframe':scene.frame_subframe,'size':size,'layer':layer.name,'passes':{},'timings':[],'scene_renders':0,'compositor_renders':0,'original_quality':{'samples':scene.cycles.samples if scene.render.engine=='CYCLES' else scene.eevee.taa_render_samples if hasattr(scene.eevee,'taa_render_samples') else None},'limitations':['opaque nonrefractive background','nonrefractive VFX','fixed frame/camera capture; sequence pending']}
    def render(key):
        path=directory/(key.lower()+'.exr')
        if path.exists():raise ValueError('기존 캡처 파일을 덮어쓰지 않습니다: '+str(path))
        scene.render.filepath=str(path);memory=_memory();wall=time.perf_counter();cpu=time.process_time();bpy.ops.render.render(write_still=True,scene=scene.name,layer=layer.name)
        result['timings'].append({'phase':key,'wall_seconds':time.perf_counter()-wall,'cpu_seconds':time.process_time()-cpu,'memory_before':memory,'memory_after':_memory()});result['scene_renders']+=1
        data=path.read_bytes();result['passes'][key]={'file':path.name,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'layer':layer.name}
    _capture_visible_plates(scene, vfx_direct, render, result['passes'])
    if background_response_ev is not None:
        from building_creator.blender.compositor_background_response import capture as capture_response
        result['background_response']=capture_response(scene,originals,modifiers,render,background_response_ev)
        result['capture_version']='1.5.0'
    for color,key in (((0.,0.,0.),'EMISSION_SOURCE'),((1.,1.,1.),'WHITE')):
        materials={};groups={}
        def probe(mat):
            if mat.as_pointer() not in materials:materials[mat.as_pointer()]=_probe_material(mat,color)
            return materials[mat.as_pointer()]
        for obj,mats in originals.items():
            for slot,mat in zip(obj.material_slots,mats):
                if mat is None:continue
                slot.link='OBJECT';slot.material=probe(mat)
        for modifier,(group,values) in modifiers.items():
            modifier.node_group=probe_geometry_nodes(group,probe,groups)
            for field,mat in values.items():modifier[field]=probe(mat)
        scene.world=_probe_world(original_world,color);scene.render.film_transparent=False;render(key)
        if key=='EMISSION_SOURCE':
            from building_creator.blender.compositor_sources import mute_emission_materials
            muted,changes=mute_emission_materials(material_references(vfx));gn={}
            for obj in vfx:
                for slot in obj.material_slots:
                    material=slot.material
                    if material in muted:slot.link='OBJECT';slot.material=muted[material]
                for modifier in obj.modifiers:
                    if modifier.type!='NODES':continue
                    values=modifier_values(modifier)
                    modifier.node_group=probe_geometry_nodes(modifier.node_group,lambda mat:muted.get(mat,mat),gn)
                    for field,value in values.items():
                        if isinstance(value,bpy.types.Material) and value in muted:modifier[field]=muted[value]
            result['probe_contract']={'version':2,'transmission':'emission-muted white minus black','emission':'original black minus emission-muted black','muted_emission_inputs':changes,'original_closure_coverage_preserved':True}
            if changes:render('BLACK')
            else:result['passes']['BLACK']=dict(result['passes']['EMISSION_SOURCE'])
    derive_transmittance(scene,layer.name,directory,result)
    return derive_emission(scene,layer.name,directory,result)


def derive_emission(scene,layer_name,directory,result):
    """Actual radiance contribution, including Eevee volume emission.

    Eevee's native Emission pass omits volume emission. Use two otherwise
    identical black probes; only the selected VFX's emission terms differ.
    The full body is already in FULL: the consumer adds only a glare halo.
    """
    import bpy,math
    from array import array
    directory=Path(directory);tree=bpy.data.node_groups.new('Capture VFX emission contribution','CompositorNodeTree');tree.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor');outputs=[]
    for key in ('EMISSION_SOURCE','BLACK'):
        image=bpy.data.images.load(str(directory/result['passes'][key]['file']),check_existing=False);image.use_half_precision=False;node=tree.nodes.new('CompositorNodeImage');node.image=image;node.layer=layer_name;outputs.append(node.outputs['Combined'])
    delta=tree.nodes.new('ShaderNodeVectorMath');delta.operation='SUBTRACT';tree.links.new(outputs[0],delta.inputs[0]);tree.links.new(outputs[1],delta.inputs[1]);out=tree.nodes.new('NodeGroupOutput');tree.links.new(delta.outputs['Vector'],out.inputs['Image']);scene.compositing_node_group=tree
    path=directory/'emission.exr'
    if path.exists():raise ValueError('기존 발광 캡처 파일을 덮어쓰지 않습니다.')
    scene.render.filepath=str(path);memory=_memory();wall=time.perf_counter();cpu=time.process_time();bpy.ops.render.render(write_still=True,scene=scene.name)
    result['timings'].append({'phase':'EMISSION_COMPOSITOR','wall_seconds':time.perf_counter()-wall,'cpu_seconds':time.process_time()-cpu,'memory_before':memory,'memory_after':_memory()});result['compositor_renders']+=1
    image=bpy.data.images.load(str(path),check_existing=False);pixels=array('f',[0])*len(image.pixels);image.pixels.foreach_get(pixels);rgb=[v for index,v in enumerate(pixels) if index%4!=3]
    if list(image.size)!=result['size'] or not rgb or any(not math.isfinite(v) for v in rgb):raise ValueError('실제 발광 기여 EXR을 해독할 수 없습니다.')
    result['emission_range']=[min(rgb),max(rgb)];data=path.read_bytes();result['passes']['EMISSION']={'file':path.name,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)};result['payload_bytes']=sum(x['bytes'] for x in {v['file']:v for v in result['passes'].values()}.values());return result


def derive_transmittance(scene,layer_name,directory,result):
    import bpy
    directory=Path(directory);size=result['size'];fmt=scene.render.image_settings
    # Derive RGB T from actual black/white camera probes. This compositor-only
    # execution has no Render Layers node, so no seventh scene render is hidden.
    tree=bpy.data.node_groups.new('Capture transmission difference','CompositorNodeTree');tree.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor')
    colors=[]
    for key in ('WHITE','BLACK'):
        im=bpy.data.images.load(str(directory/result['passes'][key]['file']),check_existing=False);im.use_half_precision=False;node=tree.nodes.new('CompositorNodeImage');node.image=im;node.layer=layer_name;colors.append(node.outputs['Combined'])
    delta=tree.nodes.new('ShaderNodeVectorMath');delta.operation='SUBTRACT';tree.links.new(colors[0],delta.inputs[0]);tree.links.new(colors[1],delta.inputs[1]);out=tree.nodes.new('NodeGroupOutput');tree.links.new(delta.outputs['Vector'],out.inputs['Image'])
    scene.compositing_node_group=tree;scene.use_nodes=True;scene.render.use_compositing=True;scene.render.compositor_precision='FULL';fmt.media_type='IMAGE';fmt.file_format='OPEN_EXR';fmt.color_mode='RGBA';fmt.color_depth='32';fmt.exr_codec='ZIP';path=directory/'transmittance.exr'
    if path.exists():raise ValueError('기존 투과 캡처 파일을 덮어쓰지 않습니다.')
    scene.render.filepath=str(path);memory=_memory();wall=time.perf_counter();cpu=time.process_time();bpy.ops.render.render(write_still=True,scene=scene.name)
    result['timings'].append({'phase':'TRANSMITTANCE_COMPOSITOR','wall_seconds':time.perf_counter()-wall,'cpu_seconds':time.process_time()-cpu,'memory_before':memory,'memory_after':_memory()});result['compositor_renders']+=1
    im=bpy.data.images.load(str(path),check_existing=False)
    from array import array
    values=array('f',[0])*len(im.pixels);im.pixels.foreach_get(values)
    import math
    rgb=[values[i] for i in range(len(values)) if i%4!=3]
    if list(im.size)!=size or not rgb or any(not math.isfinite(v) for v in rgb):raise ValueError('실제 투과 EXR을 해독할 수 없습니다.')
    result['transmittance_range']=[min(rgb),max(rgb)]
    # Never clamp a wrong probe to look valid. A failed physical contract is
    # reported with its measured range, preserving the captured evidence.
    if min(rgb)<0. or max(rgb)>1.:raise ValueError('실제 색별 투과가0–1범위를 벗어났습니다: '+str(result['transmittance_range']))
    data=path.read_bytes();result['passes']['TRANSMITTANCE']={'file':path.name,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)}
    result['payload_bytes']=sum(x['bytes'] for x in result['passes'].values());return result


def main():
    import bpy
    jobfile=Path(sys.argv[sys.argv.index('--')+1]).resolve();expected=sys.argv[sys.argv.index('--')+2];raw=jobfile.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('분리 캡처 작업 지시가 변경됐습니다.')
    job=json.loads(raw);snapshot=Path(job['snapshot']);data=snapshot.read_bytes()
    if hashlib.sha256(data).hexdigest()!=job['snapshot_sha256']:raise ValueError('분리 캡처 원본 스냅샷이 변경됐습니다.')
    # Loading the checksum-bound immutable transport uses returned IDs, never
    # a guess among live objects with similar names.
    with bpy.data.libraries.load(str(snapshot),link=False) as (source,target):
        if job['scene'] not in source.scenes:raise ValueError('스냅샷 장면이 없습니다.')
        target.scenes=[job['scene']]
    scene=target.scenes[0];bpy.context.window.scene=scene
    from building_creator.blender.compositor_capture_frames import prepare
    prepare(scene,job)
    # Pack the exact declared image bytes inside this private process before
    # rendering. A concurrent source edit is rejected, never silently sampled.
    for image in bpy.data.images:
        if image.source!='FILE' or image.packed_file:continue
        path=Path(bpy.path.abspath(image.filepath,library=image.library)).resolve();expected=job.get('external_images',{}).get(str(path))
        if expected is None or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:raise ValueError('스냅샷의 외부 이미지 내용/선택이 변경됐습니다: '+image.name)
        image.pack()
        if not image.packed_file or hashlib.sha256(bytes(image.packed_file.data)).hexdigest()!=expected:raise ValueError('외부 이미지 복사 내용이 변경됐습니다: '+image.name)
    if 'vfx_collection_path' in job:
        from building_creator.blender.compositor_provider import collection_at
        collections=[collection_at(scene,job['vfx_collection_path'])]
    else:collections=[c for c in scene.collection.children_recursive if c.name_full==job['vfx_collection']]
    if len(collections)!=1:raise ValueError('스냅샷의 명시적 VFX 컬렉션이 누락·중복됐습니다.')
    from building_creator.blender.compositor_tail import original
    prepared_source=original(scene)[0] if job.get('original_tail_active',True) else None
    auxiliary,timings=capture_tail(scene,job.get('tail_sources',[]),jobfile.parent)
    result=capture(scene,collections[0],job['layer'],jobfile.parent,background_response_ev=job.get('background_response_ev'))
    if auxiliary:
        result['capture_version']='1.5.0' if 'background_response' in result else '1.2.0';result['tail_sources']=auxiliary;result['timings']=timings+result['timings'];result['auxiliary_scene_renders']=len(timings);result['scene_renders']+=len(timings)
        result['payload_bytes']+=sum(item['bytes'] for item in {v['file']:v for v in auxiliary}.values())
    result_path=jobfile.parent/'capture-result.json';result_path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    if job.get('prepare_tail'):
        from building_creator.blender.compositor_capture import read_completed
        from building_creator.blender import compositor_prepared
        tail_inputs=[];refs,_,images=read_completed(jobfile.parent,expected_sha256=hashlib.sha256(result_path.read_bytes()).hexdigest(),tail_inputs=tail_inputs)
        output_defaults=None;profile=None
        if job.get('output_defaults'):
            from building_creator.blender import compositor_provider as provider
            manifest=job['output_defaults'];path=jobfile.parent/manifest['file']
            if path.parent!=jobfile.parent or path.name!='provider-defaults.blend' or path.is_symlink():raise ValueError('출력 기본 설정의 전송 경로가 다릅니다.')
            profile,_,_=compositor_prepared.load(path,manifest,_verify=provider.profile_verify,_tag=provider.PROFILE_TAG);output_defaults=profile[provider.PROFILE]
        root,reference=compositor_prepared.freeze(scene,prepared_source,refs,tail_inputs,tree_id=job['tree_id'],output_defaults=output_defaults,output_color=job.get('output_color'));transport=compositor_prepared.export(root,reference,jobfile.parent/'prepared-tail.blend',inputs=images);result['capture_version']='1.5.0' if 'background_response' in result else ('1.4.0' if job.get('output_color') else '1.3.0');result['prepared_tail']=transport;result['prepared_inputs']=refs;result['prepared_tail_bytes']=transport['bytes']
        if job.get('output_color') is not None:result['output_color']=job['output_color']
        if profile is not None and not profile.users:bpy.data.node_groups.remove(profile)
        if job.get('preparation_timing'):result['timings'].insert(0,job['preparation_timing'])
        result_path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')


if __name__=='__main__':
    try:main();code=0
    except BaseException:
        try:(Path(sys.argv[sys.argv.index('--')+1]).parent/'capture-error.txt').write_text(traceback.format_exc(),encoding='utf8')
        except BaseException:pass
        traceback.print_exc();code=1
    sys.stdout.flush();sys.stderr.flush();os._exit(code)
