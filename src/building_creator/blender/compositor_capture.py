"""Immutable off-process plate capture, with observational source guards.

The original scene is only read/exported. All material/world probing runs inside
a factory process against a checksum-bound copy. No name/proximity matching is
used against live scene data, and cancellation never terminates another Blender.
"""
from pathlib import Path
import hashlib,json,math,os,subprocess,tempfile
import bpy

from building_creator.blender.adapters.execution import main_thread
from building_creator.blender.observation import semantic_values,node_signature,mesh_signature,material_signature,buffer_hash
from building_creator.blender.adapters.scene_look import source_animation_facts,source_world_facts
from building_creator.core.values import digest,new_id


def _pointer(item):return [item.as_pointer(),item.session_uid] if item else None


def _pointers(value):
    # Blender's rna_type Struct can pass isinstance(ID) despite not being an
    # actual datablock. Observe real ID relationships, not type descriptors.
    return {r.identifier:_pointer(getattr(value,r.identifier)) for r in value.bl_rna.properties if r.identifier!='rna_type' and r.type=='POINTER' and isinstance(getattr(value,r.identifier,None),bpy.types.ID)}


def _custom(value):
    from mathutils import Vector,Color,Quaternion,Euler,Matrix
    if isinstance(value,bpy.types.ID):return _pointer(value)
    if isinstance(value,(Vector,Color,Quaternion,Euler,Matrix)):return [_custom(v) for v in value]
    if hasattr(value,'to_dict'):return _custom(value.to_dict())
    if hasattr(value,'to_list'):return _custom(value.to_list())
    if isinstance(value,dict):return {k:_custom(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [_custom(v) for v in value]
    return value


def _animation(owner):
    # Scripted/user callbacks are not executed in an untrusted factory worker.
    if owner.animation_data and owner.animation_data.drivers:raise ValueError('Python/외부 드라이버가 있는 렌더 입력은 제공자 연결 검증이 먼저 필요합니다: '+owner.name_full)
    return source_animation_facts(owner)


def source_facts(scene,collection,layer,*,compositor=None,_auxiliary=False,provider_prepare=False):
    main_thread()
    if not (_auxiliary and provider_prepare) and (scene.camera is None or scene.camera not in set(scene.objects)):raise ValueError('실제 카메라를 명시하세요.')
    if not _auxiliary and collection not in scene.collection.children_recursive:raise ValueError('이 장면의 실제 VFX 컬렉션을 명시하세요.')
    if layer not in list(scene.view_layers):raise ValueError('이 장면의 실제 렌더 레이어를 명시하세요.')
    from building_creator.blender.compositor_sources import dependencies,material_references,modifier_values
    objects=dependencies(scene.objects)
    caches={};nodes=[];seen=set();external_images={}
    def tree(t):
        if t is None or t.as_pointer() in seen:return
        from building_creator.blender.compositor_resource import interface_facts
        seen.add(t.as_pointer());nodes.append([_pointer(t),node_signature(t,caches,curve_mappings=True,id_resolver=_pointer),_animation(t),_custom(dict(t.items())),[_custom(modifier_values(n)) for n in t.nodes],interface_facts(t,_pointer),[[node.name,node.label] for node in t.nodes]])
        for n in t.nodes:
            if n.bl_idname in ('GeometryNodeSimulationInput','GeometryNodeSimulationOutput','GeometryNodeBake'):raise ValueError('시뮬레이션/베이크 입력의 고정 프레임 캡처는 제공자 검증이 필요합니다.')
            if n.bl_idname=='ShaderNodeScript':raise ValueError('외부 OSL 스크립트 캡처는 제공자 검증이 필요합니다.')
            image=getattr(n,'image',None)
            if image:
                if image.source not in ('FILE','GENERATED'):raise ValueError('시퀀스/타일/영상 이미지 캡처는 후속 구현입니다: '+image.name_full)
                if image.source=='FILE' and not image.packed_file:
                    path=Path(bpy.path.abspath(image.filepath,library=image.library)).resolve()
                    if not path.is_file():raise ValueError('캡처 원본 이미지 참조가 끊어졌습니다: '+image.name_full)
                    external_images[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
            tree(getattr(n,'node_tree',None))
    records=[]
    for obj in sorted(objects,key=lambda obj:obj.session_uid):
        if obj.type not in ('MESH','LIGHT','CAMERA','EMPTY','CURVE','SURFACE','FONT'):raise ValueError('현재 분리 캡처의 미지원 객체입니다: '+obj.name_full+' / '+obj.type)
        if obj.constraints or obj.particle_systems or obj.rigid_body or obj.rigid_body_constraint:raise ValueError('외부 평가/입자/물리 입력은 제공자 검증이 필요합니다: '+obj.name_full)
        mods=[]
        for m in obj.modifiers:
            if m.type in ('FLUID','CLOTH','SOFT_BODY','PARTICLE_SYSTEM','DYNAMIC_PAINT','MESH_CACHE','MESH_SEQUENCE_CACHE'):raise ValueError('외부 캐시/물리 수정자의 분리 캡처는 제공자 검증이 필요합니다: '+obj.name_full)
            if m.type=='NODES':tree(m.node_group)
            mods.append([semantic_values(m),_pointers(m),_custom(modifier_values(m))])
        mats=[]
        for slot in obj.material_slots:
            mat=slot.material
            if mat:
                tree(mat.node_tree);mats.append([_pointer(mat),semantic_values(mat),material_signature(mat,caches),_animation(mat),slot.link])
            else:mats.append(None)
        data=obj.data;datafact=None
        if data:
            if obj.type=='MESH':
                datafact=[mesh_signature(data),buffer_hash(data.corner_normals,'vector',3)]
                if data.shape_keys:_animation(data.shape_keys)
            elif obj.type in ('CURVE','SURFACE','FONT'):
                splines=[]
                for spline in data.splines:
                    splines.append([semantic_values(spline),[semantic_values(p) for p in spline.bezier_points],[semantic_values(p) for p in spline.points]])
                datafact=[semantic_values(data),splines]
            else:
                datafact=[semantic_values(data),_pointers(data)]
                if obj.type=='CAMERA':datafact.append([semantic_values(data.dof),_pointers(data.dof),semantic_values(data.stereo)])
                if obj.type=='LIGHT':tree(data.node_tree)
            datafact=[_pointer(data),datafact,_animation(data)]
        records.append([_pointer(obj),semantic_values(obj),_pointers(obj),list(map(list,obj.matrix_world)),mods,mats,datafact,_animation(obj)])
    if scene.world:tree(scene.world.node_tree)
    referenced_materials=[]
    for material in sorted(material_references(objects),key=lambda item:item.session_uid):
        tree(material.node_tree);referenced_materials.append([_pointer(material),semantic_values(material),material_signature(material,caches),_animation(material)])
    # The source tail is preserved, not bypassed unnoticed. A user edit while
    # capture runs invalidates confirmation even if the pixel input is stable.
    compositor_tree=scene.compositing_node_group if compositor is None else compositor['tree']
    tree(compositor_tree)
    override=layer.material_override
    if override:tree(override.node_tree)
    auxiliary=[]
    if not _auxiliary:
        from building_creator.blender.compositor_tail import sources,original
        source_tree,source_flags=original(scene)
        tree(source_tree)
        for item in sources(scene,tree=source_tree,enabled=source_flags['use_compositing'],pending_provider=provider_prepare):
            source=item['scene'];source_layer=item['layer']
            if not provider_prepare and [source.frame_current,source.frame_subframe]!=[scene.frame_current,scene.frame_subframe]:raise ValueError('보조 장면의 고정 프레임이 다릅니다: '+source.name_full)
            auxiliary.append({'node_path':item['node_path'],'channels':item['channels'],'source':source_facts(source,None,source_layer,_auxiliary=True,provider_prepare=provider_prepare)})
    collections=[]
    for c in [scene.collection,*scene.collection.children_recursive]:collections.append([_pointer(c),semantic_values(c),[_pointer(o) for o in c.objects],[_pointer(x) for x in c.children]])
    def layers(item):return [_pointer(item.collection),semantic_values(item),[layers(c) for c in item.children]]
    settings=semantic_values(scene);render=semantic_values(scene.render)
    if compositor is not None:
        settings['use_nodes']=compositor['flags']['use_nodes'];render['use_compositing']=compositor['flags']['use_compositing'];render['compositor_precision']=compositor['flags']['precision']
    from building_creator.blender.compositor_provider import facts as provider_facts
    from building_creator.blender.compositor_color_curves import capture as color_curves
    return _custom({'scene':_pointer(scene),'settings':settings,'render':render,'image_settings':semantic_values(scene.render.image_settings),'engine':semantic_values(scene.cycles if scene.render.engine=='CYCLES' else scene.eevee),'camera':_pointer(scene.camera),'frame':[scene.frame_current,scene.frame_subframe],
            'world':source_world_facts(scene.world,'unowned-compositor-source'),'nodes':nodes,'objects':records,'collections':collections,'layer':layers(layer.layer_collection),'layer_settings':semantic_values(layer),'selection':_pointer(collection),
            'original_compositor':_pointer(compositor_tree),'document':scene.get('bc_scene_look_document'),'external_images':external_images,'referenced_materials':referenced_materials,
            'layer_override':[_pointer(override),material_signature(override,caches),_animation(override)] if override else None,
            'aovs':[[a.name,a.type] for a in layer.aovs],'auxiliary':auxiliary,'provider':provider_facts(scene) if not _auxiliary else None,
            'output_color':[semantic_values(scene.view_settings),semantic_values(scene.display_settings),semantic_values(scene.sequencer_colorspace_settings)],'output_curves':color_curves(scene.view_settings.curve_mapping),'scene_animation':_animation(scene)})


def response_ev(value):
    """Explicit optional measurement request, never a slider-derived guess."""
    if value is None:return None
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not -16<=value<=16 or value==0:
        raise ValueError('배경 응답 캡처 EV는 0이 아닌 -16~16의 유한 수입니다.')
    return float(value)


def response_receipt(receipt):
    """Bind the extra full RGBA plate to its native measurement contract."""
    marker=receipt.get('background_response');plate=receipt.get('passes',{}).get('EXPOSED_FULL')
    if receipt.get('capture_version') != '1.5.0':
        if marker is not None or plate is not None:
            raise ValueError('노출 응답이 포함된 캡처에는 형식 1.5가 필요합니다.')
        return None
    if not isinstance(marker,dict) or not isinstance(plate,dict):raise ValueError('배경 응답 영수증과 실제 EXPOSED_FULL 입력이 함께 필요합니다.')
    ev=response_ev(marker.get('exposure_ev'))
    if ev is None or marker.get('version')!=1 or marker.get('gain')!=2.**ev or marker.get('method')!='CAMERA_EMISSION_GAIN' or marker.get('illumination_preserved') is not True or marker.get('vfx_materials_preserved') is not True or marker.get('render_role')!='EXPOSED_FULL' or receipt.get('engine')!='BLENDER_EEVEE' or plate.get('layer')!=receipt.get('layer'):
        raise ValueError('배경 응답의 실제 측정 계약·엔진·레이어가 다릅니다.')
    return ev


def response_reference(ref,receipt,ev):
    item=receipt['passes']['EXPOSED_FULL']
    if not isinstance(ref,dict) or response_ev(ref.get('background_response_ev'))!=ev or ref.get('sha256')!=item['sha256'] or ref.get('size')!=receipt['size'] or ref.get('space')!='SCENE_LINEAR' or ref.get('alpha')!='PREMULTIPLIED' or ref.get('channel')!='Combined' or ref.get('layer')!=receipt['layer']:
        raise ValueError('EXPOSED_FULL 참조와 배경 응답 영수증이 다릅니다.')


class Capture:
    def __init__(self,scene,collection,layer,*,directory=None,isolated=False,tree_id=None,frame=None,background_response_ev=None):
        main_thread()
        background_response_ev=response_ev(background_response_ev)
        if background_response_ev is not None:
            if frame is not None:raise ValueError('배경 응답 측정은 현재 고정 프레임 캡처만 지원합니다.')
            if scene.render.engine!='BLENDER_EEVEE':raise ValueError('배경 응답 측정은 EEVEE 원본을 사용합니다.')
        if frame is not None:
            from building_creator.blender.compositor_capture_frames import requested_frame
            requested_frame(scene,frame)
            if not isolated:raise ValueError('프레임 범위는 원본을 보존하는 독립 결과 캡처를 사용합니다.')
        from building_creator.blender.compositor_output import color_settings
        output_color=color_settings(scene) if isolated else None
        from building_creator.blender.compositor_tail import require_static_writer
        if not isolated:require_static_writer(scene)
        self.scene=scene;self.collection=collection;self.layer=layer;self.process=None;self.log=None;self.files={};self.images=[];self.closed=False;self.isolated=isolated;self.prepared={};self.phase='NEW'
        from building_creator.blender import compositor_provider
        self.provider=compositor_provider.identify(scene) if isolated else None
        # Native partial Scene writing requires synchronized view-layer bases.
        # This belongs to explicit capture preparation, not source_facts.
        for view in scene.view_layers:view.update()
        facts=source_facts(scene,collection,layer,provider_prepare=bool(self.provider));self.before=digest(facts)
        from building_creator.blender.compositor_tail import sources
        self.tail_sources=sources(scene,pending_provider=bool(self.provider));self.tail_inputs=[]
        external_images=dict(facts['external_images'])
        for item in facts['auxiliary']:external_images.update(item['source']['external_images'])
        self.root=Path(tempfile.mkdtemp(prefix='bc-compositing-',dir=directory));self.config=self.root/'config';self.temp=self.root/'temp';self.config.mkdir();self.temp.mkdir()
        snapshot=self.root/'source.blend';bpy.data.libraries.write(str(snapshot),{scene},path_remap='ABSOLUTE',fake_user=False,compress=True)
        self._record(snapshot)
        if digest(source_facts(scene,collection,layer,provider_prepare=bool(self.provider)))!=self.before:raise ValueError('스냅샷 중 원본 렌더 입력이 변경됐습니다.')
        from building_creator.blender.compositor_tail import original
        job={'snapshot':str(snapshot),'snapshot_sha256':self.files[snapshot][0],'scene':scene.name_full,'vfx_collection':collection.name_full,'vfx_collection_path':compositor_provider.collection_path(scene,collection),'layer':layer.name,'external_images':external_images,'output_color':output_color,
             'prepare_tail':isolated,'tree_id':tree_id or new_id('ctail'),'original_tail_active':original(scene)[1]['use_compositing'],
             'tail_sources':[{'node_path':s['node_path'],'scene':s['scene'].name_full,'layer':s['layer'].name,'channels':s['channels']} for s in self.tail_sources]}
        if self.provider:job['provider']=self.provider
        if background_response_ev is not None:job['background_response_ev']=background_response_ev
        if frame is not None:job['frame_override']=frame
        self.job=job
        jobfile=self.root/'capture-job.json';jobfile.write_text(json.dumps(job),encoding='utf8');self._record(jobfile)
        self._spawn(jobfile,'PREPARE' if self.provider else 'RENDER')

    def _spawn(self,jobfile,phase):
        self.phase=phase;datafiles=self.root/('datafiles-'+phase.lower());datafiles.mkdir()
        env=dict(os.environ);env.update(TEMP=str(self.temp),TMP=str(self.temp),TMPDIR=str(self.temp),BLENDER_USER_CONFIG=str(self.config),BLENDER_USER_DATAFILES=str(datafiles),PYTHONPYCACHEPREFIX=str(self.temp/'pycache'))
        script='compositor_provider_worker.py' if phase=='PREPARE' else 'compositor_worker.py'
        command=[bpy.app.binary_path,'--background','--factory-startup','--disable-autoexec','--python',str(Path(__file__).with_name(script)),'--',str(jobfile),self.files[jobfile][0]]
        self.log=(self.root/(phase.lower()+'-worker.log')).open('xb');self.process=subprocess.Popen(command,env=env,stdout=self.log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)

    def _record(self,path):
        stat=path.stat();self.files[path]=(hashlib.sha256(path.read_bytes()).hexdigest(),stat.st_ino,stat.st_size)

    def poll(self):
        main_thread();code=self.process.poll()
        if code is None or code or self.phase!='PREPARE':return code
        if self.log and not self.log.closed:self.log.close()
        error=self.root/'capture-error.txt'
        if error.exists():return 1
        self.unchanged()
        from building_creator.blender.compositor_provider import verify_code
        verify_code(self.provider)
        file=self.root/'provider-prepared.json';receipt=json.loads(file.read_text(encoding='utf8'));self._record(file)
        if receipt.get('version')!=1 or receipt.get('input_job_sha256')!=self.files[self.root/'capture-job.json'][0] or receipt.get('provider')!=self.provider:raise ValueError('제공자 준비 영수증의 실제 입력이 다릅니다.')
        path=self.root/receipt['snapshot']
        if path.parent!=self.root or path.is_symlink() or path.name!='prepared-source.blend' or path.stat().st_size!=receipt['bytes'] or hashlib.sha256(path.read_bytes()).hexdigest()!=receipt['sha256']:raise ValueError('준비된 제공자 스냅샷이 변경됐습니다.')
        self._record(path);self.preparation_receipt=receipt
        defaults=receipt['output_defaults'];profile=self.root/defaults['file']
        if profile.parent!=self.root or profile.is_symlink() or profile.name!='provider-defaults.blend' or profile.stat().st_size!=defaults['bytes'] or hashlib.sha256(profile.read_bytes()).hexdigest()!=defaults['sha256']:raise ValueError('출력 기본 설정 전송의 실제 바이트가 변경됐습니다.')
        self._record(profile)
        job={**self.job,'snapshot':str(path),'snapshot_sha256':receipt['sha256'],'scene':receipt['scene'],'vfx_collection':receipt['vfx_collection'],'tail_sources':receipt['tail_sources'],'preparation_timing':receipt['timing'],'output_defaults':defaults}
        if 'frame_override' in self.job:
            if receipt.get('evaluated_frame')!=self.job['frame_override'] or not isinstance(receipt.get('evaluated_output_color'),dict):raise ValueError('제공자의 평가 프레임/출력 색 기록이 없습니다.')
            job['evaluated_output_color']=receipt['evaluated_output_color']
        jobfile=self.root/'render-job.json';jobfile.write_text(json.dumps(job),encoding='utf8');self._record(jobfile);self._spawn(jobfile,'RENDER');return None

    def unchanged(self,*,compositor=None):
        main_thread()
        # An isolated snapshot describes the derived result, not the source
        # renderer. Read the actual untouched source; never substitute the old
        # result graph/flags into its capture signature on recapture.
        if compositor is not None and compositor.get('target') is not None:compositor=None
        if digest(source_facts(self.scene,self.collection,self.layer,compositor=compositor,provider_prepare=bool(self.provider)))!=self.before:raise ValueError('캡처 이후 원본 장면·재질·참조·컴포지터가 변경됐습니다. 기존 장면을 유지하고 다시 캡처하세요.')

    def result(self):
        main_thread()
        if self.poll() is None:raise ValueError('분리 렌더가 진행 중입니다.')
        if self.log and not self.log.closed:self.log.close()
        self.unchanged()
        if self.provider:
            from building_creator.blender.compositor_provider import verify_code
            verify_code(self.provider)
        error=self.root/'capture-error.txt'
        if self.process.returncode or error.exists():raise ValueError(error.read_text(encoding='utf8') if error.exists() else '분리 렌더 프로세스가 실패했습니다. 원본은 유지됩니다.')
        path=self.root/'capture-result.json';receipt=json.loads(path.read_text(encoding='utf8'));self._record(path)
        if response_receipt(receipt)!=self.job.get('background_response_ev'):raise ValueError('선택한 배경 응답 EV와 완료 측정이 다릅니다.')
        refs,receipt,images=read_completed(self.root,expected_sha256=self.files[path][0],tail_inputs=self.tail_inputs,prepared=self.prepared)
        self.images.extend(images)
        try:
            if 'frame_override' in self.job:
                from building_creator.blender.compositor_output import COLOR
                from building_creator.blender.adapters.restoration import value
                if receipt.get('frame')!=self.job['frame_override'] or receipt.get('subframe')!=0. or not isinstance(receipt.get('output_color'),dict) or not self.prepared or value(self.prepared['root'].get(COLOR))!=receipt['output_color']:raise ValueError('실제 프레임과 준비 입력의 평가 출력 색이 다릅니다.')
            for item in receipt['passes'].values():self._record(self.root/item['file'])
            for item in receipt.get('tail_sources',[]):self._record(self.root/item['file'])
            if receipt.get('prepared_tail'):self._record(self.root/receipt['prepared_tail']['file'])
        except BaseException:
            self.discard_images();self.tail_inputs.clear();raise
        return refs,receipt

    def discard_images(self):
        if self.prepared:
            from building_creator.blender import compositor_prepared
            root=self.prepared.get('root')
            if root is not None and not root.users:
                compositor_prepared.verify(root,self.prepared['reference']);compositor_prepared.release(self.prepared.get('groups',[]))
            self.prepared={}
        for image in reversed(self.images):
            if image.users==0:bpy.data.images.remove(image)
        self.images=[]

    def cancel(self):
        # Popen's exact child handle, not a process name/port/foreign PID.
        if self.process and self.process.poll() is None:self.process.terminate();self.process.wait()
        if self.log and not self.log.closed:self.log.close()
        self.discard_images()

    def cleanup(self):
        """Release only unchanged, exact recorded files; retain all surprises."""
        if self.process and self.process.poll() is None:raise ValueError('실행 중 캡처는 먼저 취소하세요.')
        if self.log and not self.log.closed:self.log.close()
        retained=[]
        for path,(sha,ino,size) in self.files.items():
            if not path.exists():continue
            stat=path.stat()
            if stat.st_ino==ino and stat.st_size==size and hashlib.sha256(path.read_bytes()).hexdigest()==sha:path.unlink()
            else:retained.append(str(path))
        # Logs, crash reports, worker partials, unexpected/config files remain
        # recovery evidence. Never recursively clean an arbitrary temp tree.
        for p in (self.config,self.temp,self.root):
            try:p.rmdir()
            except OSError:pass
        self.closed=True;return retained


def read_completed(directory,*,expected_sha256,tail_inputs=None,prepared=None):
    """Resume only the binding stage of a completed, checksum-bound capture.

    This also supports focused recovery/revalidation without rendering again.
    The caller must retain the returned Images until transaction publication.
    """
    main_thread()
    from building_creator.blender import compositor_inputs
    root=Path(directory).resolve();raw=(root/'capture-result.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=expected_sha256:raise ValueError('완료된 분리 캡처 기록이 변경됐습니다.')
    receipt=json.loads(raw)
    measured_ev=response_receipt(receipt)
    if receipt.get('capture_version') not in ('1.0.0','1.1.0','1.2.0','1.3.0','1.4.0','1.5.0'):raise ValueError('미지원 분리 캡처 기록은 보존합니다.')
    if receipt['capture_version'] in ('1.1.0','1.2.0','1.3.0','1.4.0','1.5.0'):
        probe=receipt.get('probe_contract',{})
        if probe.get('version')!=2 or probe.get('emission')!='original black minus emission-muted black' or probe.get('transmission')!='emission-muted white minus black' or probe.get('original_closure_coverage_preserved') is not True or 'EMISSION' not in receipt.get('passes',{}):
            raise ValueError('분리 캡처의 실제 투과/발광 계약이 누락됐습니다.')
    if receipt.get('prepared_tail'):
        if prepared is None:raise ValueError('준비된 합성 꼬리를 생략하지 않습니다. 독립 결과 경로가 필요합니다.')
        from building_creator.blender import compositor_prepared
        for item in [*receipt['passes'].values(),*receipt.get('tail_sources',[])]:
            path=root/item['file']
            if path.parent!=root or path.suffix!='.exr' or path.is_symlink() or path.stat().st_size!=item['bytes'] or hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']:raise ValueError('준비된 합성의 실제 입력 전송이 변경됐습니다.')
        transport=receipt['prepared_tail'];path=root/transport['file']
        if path.parent!=root or path.suffix!='.blend' or path.is_symlink():raise ValueError('잘못된 준비 꼬리 전송 경로입니다.')
        source,groups,images=compositor_prepared.load(path,transport)
        try:
            refs=receipt['prepared_inputs']
            if measured_ev is not None:response_reference(refs.get('EXPOSED_FULL'),receipt,measured_ev)
            elif 'EXPOSED_FULL' in refs:raise ValueError('배경 응답 영수증이 없는 준비 입력입니다.')
            for ref in [*refs.values(),*transport['reference']['inputs'].values()]:
                matches=[im for im in bpy.data.images if im.get('bc_compositor_image_id')==ref['image_id']]
                if not matches:
                    # Older prepared transports contain only tail-used images.
                    # Recover unused BG/guide roles from the same verified receipt,
                    # with the exact declared ID; never guess a replacement pass.
                    files={item['file']:item for item in receipt['passes'].values() if item['sha256']==ref['sha256']}
                    if measured_ev is not None and ref is refs.get('EXPOSED_FULL'):
                        # Equal pixels (for example a black response) do not
                        # make the explicitly measured role ambiguous.
                        item=receipt['passes']['EXPOSED_FULL'];files={item['file']:item}
                    if len(files)!=1:raise ValueError('준비된 입력의 정확한 파생 파일 대응이 없습니다.')
                    item=next(iter(files.values()));images.append(compositor_inputs.load(root/item['file'],expected_sha256=ref['sha256'],size=ref['size'],image_id=ref['image_id']))
                compositor_inputs.resolve(ref)
        except BaseException:
            # Only allocations returned by this append, including recovered
            # packed images. A previously published matching tree has no receipt.
            compositor_prepared.release(groups)
            for image in reversed(images):
                if image.users == 0:
                    bpy.data.images.remove(image)
            raise
        prepared.update(root=source,groups=groups,images=images,reference=transport['reference'])
        return refs,receipt,images
    refs={};images=[]
    auxiliary=[]
    if receipt.get('tail_sources') and tail_inputs is None:raise ValueError('보조 장면 입력을 생략하지 않습니다. 새 바인딩 경로가 필요합니다.')
    try:
        for role,item in receipt['passes'].items():
            path=root/item['file']
            if path.parent!=root or path.suffix!='.exr' or path.is_symlink():raise ValueError('잘못된 캡처 출력 경로입니다.')
            data=path.read_bytes()
            if len(data)!=item['bytes'] or hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('캡처 출력 바이트가 변경됐습니다.')
            if role in ('WHITE','BLACK','EMISSION_SOURCE'):continue
            image=compositor_inputs.load(path,expected_sha256=item['sha256'],size=receipt['size']);images.append(image)
            ref={'image_id':image['bc_compositor_image_id'],'sha256':item['sha256'],'size':receipt['size'],'space':'SCENE_LINEAR','alpha':'PREMULTIPLIED' if role in ('FULL','BACKGROUND','EMISSION','EXPOSED_FULL') else 'DATA','channel':'Combined' if 'layer' in item else 'Image'}
            if 'layer' in item:ref['layer']=item['layer']
            if role=='EXPOSED_FULL':
                ref['background_response_ev']=measured_ev;response_reference(ref,receipt,measured_ev)
            refs[role]=ref
        for item in receipt.get('tail_sources',[]):
            path=root/item['file']
            if path.parent!=root or path.suffix!='.exr' or path.is_symlink():raise ValueError('잘못된 보조 캡처 출력 경로입니다.')
            data=path.read_bytes()
            if len(data)!=item['bytes'] or hashlib.sha256(data).hexdigest()!=item['sha256'] or item['size']!=receipt['size']:raise ValueError('보조 캡처의 실제 바이트·영역이 변경됐습니다.')
            image=compositor_inputs.load(path,expected_sha256=item['sha256'],size=item['size']);images.append(image)
            channels={channel:{'image_id':image['bc_compositor_image_id'],'sha256':item['sha256'],'size':item['size'],'space':'SCENE_LINEAR','alpha':'PREMULTIPLIED' if channel=='Image' else 'DATA','layer':item['layer'],'channel':'Combined' if channel=='Image' else channel} for channel in item['channels']}
            auxiliary.append({'node_path':item['node_path'],'layer':item['layer'],'inputs':channels})
        for prefix,key in (('BG_','BACKGROUND'),('FULL_','FULL')):
            for suffix,channel in (('DEPTH','Depth'),('NORMAL','Normal')):refs[prefix+suffix]={**refs[key],'alpha':'DATA','channel':channel}
            coverage='BG_COVERAGE' if prefix=='BG_' else 'FULL_COVERAGE';refs[prefix+'MASK']={**refs[coverage],'channel':'Alpha'}
        refs.pop('BG_COVERAGE');refs.pop('FULL_COVERAGE')
        for reference in [*refs.values(),*(ref for item in auxiliary for ref in item['inputs'].values())]:
            group=bpy.data.node_groups.new('BC verify input pass','CompositorNodeTree')
            try:compositor_inputs.socket(group,reference)
            finally:bpy.data.node_groups.remove(group)
        if tail_inputs is not None:tail_inputs.extend(auxiliary)
        return refs,receipt,images
    except BaseException:
        for image in reversed(images):
            if image.users==0:bpy.data.images.remove(image)
        raise
