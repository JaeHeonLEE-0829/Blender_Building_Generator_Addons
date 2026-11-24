"""Observe Blender on main thread; pure workers propose the existing document pair."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from building_creator.core.values import digest,canonical_json
from building_creator.blender.adapters.environment import load_environment,load_environment_plan
from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene
from building_creator.application.services.transaction import Cancelled

def inputs(scene):
    s=scene.bc_environment
    return (tuple(sorted(x.parcel_id for x in s.layout_targets if x.selected)),tuple(sorted((x.key,x.label,x.weight) for x in s.layout_presets)),s.layout_seed,s.layout_height,s.layout_margin)

def raw(scene):return tuple(scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))

def surface_image_evidence(preset):
    """Observe declared preset images without changing the preset or loading Blender IDs."""
    import bpy,hashlib
    from building_creator.application.commands.designs import validate_preset,PRESET_TEXTURE_VERSION,PRESET_ASSET_IMAGE_VERSION
    from building_creator.application.commands.village_textures import references,PREFIX
    if preset['version'] in (PRESET_TEXTURE_VERSION,PRESET_ASSET_IMAGE_VERSION):
        validate_preset(preset)
        return {}
    result={}
    for reference in references(validate_preset(preset).to_dict()):
        if reference.startswith(PREFIX):raise ValueError('프리셋 이미지 묶음이 아직 해제되지 않았습니다: '+reference)
        path=Path(bpy.path.abspath(reference)).resolve()
        try:
            before=path.stat();h=hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
            after=path.stat()
        except OSError as exc:raise ValueError('프리셋 원본 이미지를 읽을 수 없습니다: '+reference+' / '+str(path)) from exc
        stamp=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
        if stamp(before)!=stamp(after) or not path.is_file():raise ValueError('읽는 중 프리셋 원본 이미지가 변경됐습니다: '+reference+' / '+str(path))
        record=(str(path),h.hexdigest())
        if reference in result and result[reference]!=record:raise ValueError('같은 이미지 원본이 읽는 중 변경됐습니다: '+reference)
        result[reference]=record
    return result

def add_presets(scene,items):
    s=scene.bc_environment
    for item in items:
        key=item['key']
        if not key.startswith('preset:') or not item.get('path'):raise ValueError('건물 프리셋 파일을 이미지 브라우저에서 선택하세요.')
    for item in items:
        if any(p.key==item['key'] for p in s.layout_presets):continue
        p=s.layout_presets.add();p.key=item['key'];p.label=item['name'];p.weight=1

def validate_target(scene,environment,pid):
    from building_creator.blender.parcel_runtime import validate
    from building_creator.core.road_frontage import KEY
    from building_creator.blender.adapters.environment import facts
    p=environment.data.get('parcels',{}).get(pid)
    if p is None:raise ValueError('선택 필지의 참조가 끊어졌습니다: '+pid)
    validate(scene,environment,environment,[{'parcel_id':pid,'before':p,'after':p,'action':'SPLIT'}])
    front=p.get('extensions',{}).get(KEY)
    if front:
        entry=next((e for e in load_environment_plan(scene).components if e.component['semantic']=='road:'+front.get('road_id','')),None)
        objects=[o for o in scene.objects if entry and o.get('bc_environment_id')==environment.building_id and o.get('bc_environment_component')==entry.component_id]
        if len(objects)!=1 or any(o.get('bc_locked') or o.get('bc_detached') or digest(facts(o))!=o.get('bc_environment_realized') for o in objects):raise ValueError('도로 전면의 실제 오브젝트가 누락·잠금·분리·직접 수정됐습니다.')

def prepare_items(items,cancelled):
    from building_creator.application.commands.designs import validate_preset
    from building_creator.core.design_identity import imported
    from building_creator.application.services.building import BuildingService
    from building_creator.blender import runtime
    result=[]
    for item in items:
        if cancelled():raise Cancelled('자동배치 미리보기 취소')
        value=dict(item)
        if not value.get('error'):
            try:
                bp=value.get('prepared_blueprint') or validate_preset(value['preset'])
                document=bp.to_dict()
                if document['asset_bindings']:
                    from building_creator.application.commands.village_assets import KEY
                    if KEY not in document.get('extensions',{}):raise ValueError('프리셋에 사용자 에셋의 독립 복사 자원이 없습니다. 원본을 유지하고 배치를 차단합니다.')
                bp=imported(bp,bp.building_id)
                value['blueprint'],value['plan'],_=BuildingService(None,runtime.diagnostics(),cache=runtime.plan_cache).prepare(bp,cancelled=cancelled)
            except ValueError as exc:value['error']=str(exc)
        result.append(value)
    return result

def proposal_steps(scene,cancelled=lambda:False):
    import hashlib
    from building_creator.blender.persistence import presets
    from building_creator.blender import city_catalog
    from building_creator.core.parcel_layout import envelope,placed
    from building_creator.application.commands.parcel_layout import propose
    from building_creator.generators.environment import EnvironmentGenerator
    from building_creator.validation.reconciliation import reconcile
    before=load_environment(scene);city=load_city(scene);signature=inputs(scene);initial=raw(scene);targets,presets_input,seed,height,margin=signature
    if before is None:raise ValueError('기존 환경과 필지를 먼저 준비하세요.')
    if city and reconcile(city.plan(before.data.get('frames')),CityAdapter(scene).bindings(city.building_id)):raise ValueError('기존 건물의 직접 수정·참조를 먼저 해결하세요.')
    items=[];paths={};images={};texture_packages={}
    for key,label,weight in presets_input:
        if cancelled():raise Cancelled('자동배치 취소')
        value={'key':key,'name':label,'weight':weight}
        try:
            name=key.removeprefix('preset:')
            if not key.startswith('preset:') or Path(name).name!=name:raise ValueError('잘못된 프리셋 참조입니다.')
            path=presets.directory()/name;content=path.read_bytes();value['checksum']=hashlib.sha256(content).hexdigest();paths[str(path)]=value['checksum'];value['preset']=presets.read(path)
            observed=surface_image_evidence(value['preset'])
            for reference,evidence in observed.items():
                if reference in images and images[reference]!=evidence:raise ValueError('프리셋 사이에서 같은 이미지 원본이 변경됐습니다: '+reference)
                images[reference]=evidence
            from building_creator.application.commands.designs import PRESET_TEXTURE_VERSION,PRESET_ASSET_IMAGE_VERSION,validate_preset
            if value['preset']['version'] in (PRESET_TEXTURE_VERSION,PRESET_ASSET_IMAGE_VERSION):
                from building_creator.blender.persistence.village_textures import prepare
                from building_creator.core.values import new_id
                source=validate_preset(value['preset'])
                resolved,package=prepare({source.building_id:source},new_id('ptx'),value['preset']['texture_resources'],preset=True)
                value['prepared_blueprint']=resolved[source.building_id];texture_packages[key]=package
        except (OSError,ValueError) as exc:value['error']=str(exc)
        items.append(value);yield
    obstacles=[]
    if city:
        from building_creator.blender.adapters.execution import load_plan
        world=city.world_placements(before.data['frames']);body_cache={}
        for p in world.values():
            bid=p['design_id']
            if bid not in body_cache:body_cache[bid]=envelope(load_plan(bid))
            obstacles.append(placed(body_cache[bid],p['position'][:2],p['yaw']))
    previous=load_environment_plan(scene)
    def work():
        prepared=prepare_items(items,cancelled)
        p=propose(before,city,targets,prepared,seed,height=height,margin=margin,obstacles=obstacles)
        from building_creator.core.vegetation import layout_conflicts
        layout_conflicts(p['environment'],previous,p['report'])
        p['blocked']=any(r['reasons'] for r in p['report'])
        if not p['blocked']:
            gen=EnvironmentGenerator();gen.seed(before,previous);plan=gen.generate(p['environment'])
            # New sites may not silently reanchor/remove existing environment plants.
            old={e.component['semantic']:e.geometry_value('groups') for e in previous.components if e.geometry_value('kind')=='ENV_SCATTER'}
            after={e.component['semantic']:e.geometry_value('groups') for e in plan.components if e.geometry_value('kind')=='ENV_SCATTER'}
            if old!=after:
                for r in p['report']:r['reasons'].append('기존 식생의 위치·종류·변형·크기·회전을 보존할 수 없습니다. 높이·대상 위치를 명시적으로 조정하세요.')
                p['blocked']=True
        return p
    pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-parcel-layout')
    try:
        future=pool.submit(work)
        while not future.done():
            if cancelled():raise Cancelled('자동배치 미리보기 취소')
            yield 'WAIT'
        p=future.result()
    finally:pool.shutdown(wait=False,cancel_futures=True)
    if raw(scene)!=initial or inputs(scene)!=signature:raise ValueError('미리보기 계산 중 입력이 변경됐습니다. 다시 미리보기하세요.')
    for r in p['report']:
        try:validate_target(scene,before,r['parcel_id'])
        except ValueError as exc:r['reasons'].append(str(exc))
    if not any(r['reasons'] for r in p['report']):
        from building_creator.blender.ground_sources import validate_links
        try:validate_links(scene,p['environment'])
        except ValueError as exc:
            for r in p['report']:r['reasons'].append(str(exc))
    p['blocked']=any(r['reasons'] for r in p['report'])
    p['texture_packages']=[texture_packages[key] for key in sorted({r['preset_key'] for r in p['report']}) if key in texture_packages]
    def sources_unchanged():
        for path,checksum in paths.items():
            if not Path(path).is_file() or hashlib.sha256(Path(path).read_bytes()).hexdigest()!=checksum:raise ValueError('프리셋 파일이 변경·삭제됐습니다. 다시 선택·미리보기하세요.')
        for item in items:
            if item.get('error'):continue
            observed=surface_image_evidence(item['preset'])
            if observed!={ref:images[ref] for ref in observed}:
                raise ValueError('프리셋 이미지 원본이 변경됐습니다. 다시 선택·미리보기하세요.')
    def validate():
        if raw(scene)!=initial:raise ValueError('장면 문서가 변경됐습니다. 자동배치를 다시 미리보기하세요.')
        sources_unchanged()
        for pid in targets:validate_target(scene,before,pid)
    def after_apply(adapter):
        if raw(scene)!=initial:raise ValueError('적용 중 장면 문서가 변경됐습니다. 원본을 유지합니다.')
        sources_unchanged()
        from building_creator.blender.adapters.execution import load_plan,load_blueprint,BlenderExecutionAdapter
        for bid,expected in p['source_plans'].items():
            actual=load_plan(bid);bp=load_blueprint(bid)
            if actual is None or bp is None or actual.hash!=expected.hash or reconcile(expected,BlenderExecutionAdapter(source_scene(bid)).bindings(bid)):raise ValueError('새 설계의 실제 형상이 미리보기 계획과 다릅니다.')
    validate.after_apply=after_apply;p['validate']=validate;p['inputs']=signature;p['before']=initial
    return p

def draw_preview(scene,p):
    import bpy,math
    from building_creator.core.frames import point
    from building_creator.operators import environment
    good=[];bad=[]
    for r in p['report']:
        parcel=p['environment'].data.get('parcels',{}).get(r['parcel_id'])
        if not parcel:continue
        poly=r['body'] or r['site_polygon'] or parcel['polygon'];frame=p['environment'].data['frames'][parcel['frame_id']];values=bad if r['reasons'] else good
        z=(r['position'][2] if r['position'] else 0)+.2
        for a,b in zip(poly,poly[1:]+poly[:1]):values.extend([point(frame,[*a,z]),point(frame,[*b,z])])
    value={'owner':'LAYOUT','document':p['environment'],'report':p['report']}
    if not bpy.app.background:
        import gpu
        from gpu_extras.batch import batch_for_shader
        shader=gpu.shader.from_builtin('UNIFORM_COLOR');value['batch']=batch_for_shader(shader,'LINES',{'pos':good});value['invalid_batch']=batch_for_shader(shader,'LINES',{'pos':bad})
        if environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
    environment._previews[scene.as_pointer()]=value
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type=='VIEW_3D':area.tag_redraw()
