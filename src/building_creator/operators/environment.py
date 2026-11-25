"""Environment preview and asynchronous realization in the existing task monitor."""
from concurrent.futures import ThreadPoolExecutor
import time
import bpy
from bpy.props import EnumProperty
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import EnvironmentAdapter, load_environment, load_environment_plan
from building_creator.blender.environment_runtime import generator
from building_creator.application.services.environment import EnvironmentService
from building_creator.application.commands.environment import apply_expression, height_stroke, road_edit, connect_placement
from building_creator.application.services.transaction import BuildingTransaction, Cancelled
from building_creator.generators.environment import hillside, raw_height
from building_creator.blender.resource_ownership import owned_steps

_active = set()
_previews = {}
_handler = None
_edits={}


def _district_options(s):
    if s.development_kind=='COMMERCIAL':
        return {'street_width':s.commercial_street_width,
                'shop_spacing':s.commercial_shop_spacing if s.commercial_custom_shop_spacing else None,
                'fixture_spacing':s.commercial_fixture_spacing}
    if s.development_kind=='INDUSTRIAL':
        return {'factory_offset':s.industrial_factory_offset,
                'plot_gap':s.industrial_plot_gap if s.industrial_custom_plot_gap else None}
    if s.development_kind=='GREEN':
        from building_creator.generators.green import FIELDS
        return {key:getattr(s,'green_'+key) for key in FIELDS}
    if s.development_kind=='COUNTRYSIDE':
        return {'tree_spacing':s.countryside_tree_spacing}
    return {}


def _input_signature(scene):
    from building_creator.core.values import digest
    s=scene.bc_environment
    green_values=_district_options(s)
    return digest([s.start,s.development_kind,s.crossing_rule,green_values,s.size,s.seed,s.expression,s.roads,s.vegetation,s.buildings,
                   s.starter_0,s.starter_1,s.starter_2,
                   s.ground.as_pointer() if s.ground else None,list(scene.cursor.location),scene.get('bc_city_document')])


def _starter_proposal(scene,env):
    from building_creator.blender.environment_starters import selected
    from building_creator.blender.adapters.city import load_city
    from building_creator.core.city import CityDocument,placement,footprint
    s=scene.bc_environment
    if s.start!='HILLSIDE' or not s.buildings:return env,None,[]
    gid=next(iter(env.data['grounds']));ground=env.data['grounds'][gid]
    if ground['kind']!='TERRAIN':return env,None,[]
    if s.size<80:raise ValueError('건물 3채 시작 장면은 최소 80m 구역이 필요합니다.')
    city=load_city(scene) or CityDocument();items=selected(scene)
    from building_creator.blender.city_catalog import design_shapes
    from building_creator.core.city import collisions
    shapes=design_shapes(scene)
    ox,oy,_=ground['origin']
    for item in items:
        bp=item['blueprint'];x=ox+item['x'];y=oy+13
        p=placement(bp.building_id,(x,y,raw_height(ground,x,y)))
        shape=footprint(bp.to_dict()['parameters']);shapes[bp.building_id]=shape
        hits=collisions(p,shape,city.data['placements'],shapes)
        if hits:raise ValueError('시작 건물이 기존 배치와 겹칩니다: '+', '.join(hits))
        def add(d):
            d['designs'][bp.building_id]={'design_id':bp.building_id,'name':item['name']}
            d['placements'][p['placement_id']]=p
        city=city.edited(add)
        env,city=connect_placement(env,city,p['placement_id'],footprint(bp.to_dict()['parameters']),gid)
        item['placement']=city.data['placements'][p['placement_id']]
    return env,city,items


def cancel_all():
    from building_creator.blender.compositor_runtime import cancel_all as cancel_compositors
    cancel_compositors()
    from building_creator.operators.bridges import cancel_all as cancel_bridges
    cancel_bridges()
    from building_creator.operators.water_network import cancel_all as cancel_water
    cancel_water()
    from building_creator.operators.coasts import cancel_all as cancel_coasts
    cancel_coasts()
    from building_creator.operators.cultivation import cancel_all as cancel_cultivation
    cancel_cultivation()
    from building_creator.blender.look_runtime import cancel_all as cancel_looks
    cancel_looks()
    from building_creator.operators.utility_connections import cancel_all as cancel_utilities
    cancel_utilities()
    from building_creator.operators.road_crossings import cancel_all as cancel_crossings
    cancel_crossings()
    from building_creator.operators.facilities import cancel_all as cancel_facilities
    cancel_facilities()
    from building_creator.operators.yards import cancel_all as cancel_yards
    cancel_yards()
    from building_creator.operators.parcel_movement import cancel_all as cancel_movements
    cancel_movements()
    from building_creator.operators.fences import cancel_all as cancel_fences
    cancel_fences()
    from building_creator.operators.road_junctions import cancel_all as cancel_junctions
    cancel_junctions()
    from building_creator.operators.roads import cancel_all as cancel_roads
    cancel_roads()
    from building_creator.operators.vegetation import cancel_all as cancel_vegetation
    cancel_vegetation()
    from building_creator.operators.parcel_layout import cancel_all as cancel_layout
    cancel_layout()
    from building_creator.operators.parcels import cancel_all as cancel_parcels
    cancel_parcels()
    from building_creator.operators.regions import cancel_all as cancel_regions
    cancel_regions()
    from building_creator.operators.ground import cancel_all as cancel_ground
    cancel_ground()
    from building_creator.operators.environment_brush import cancel_all as cancel_brushes
    cancel_brushes()
    for job in tuple(_active):
        job.cancel(bpy.context)
    _previews.clear()
    _edits.clear()
    global _handler
    if _handler is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handler, 'WINDOW'); _handler = None


def _draw_preview():
    scene = bpy.context.scene
    from building_creator.blender.live_apply import is_preview_suppressed
    if is_preview_suppressed(scene):
        return
    value = _previews.get(scene.as_pointer())
    if not value or ('current' in value and not value['current']()):
        return
    import gpu
    from gpu_extras.batch import batch_for_shader
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    shader.bind(); shader.uniform_float('color', (1.,.55,.05,1.) if value.get('owner') in ('REGION','PARCEL','LAYOUT','ROAD','WATER','CULTIVATION') else (.25,.8,.5,.6))
    depth=gpu.state.depth_test_get()
    depth_mask=gpu.state.depth_mask_get()
    line_width=gpu.state.line_width_get()
    if value.get('owner') in ('REGION','PARCEL','LAYOUT','ROAD','WATER','CULTIVATION'):gpu.state.depth_test_set('NONE')
    gpu.state.blend_set('ALPHA')
    try:
        layered=value.get('layered_batches')
        if layered:
            gpu.state.depth_test_set('LESS_EQUAL')
            for batch_item,color,width_px,write_depth in layered:
                gpu.state.depth_mask_set(write_depth)
                if width_px>0:
                    gpu.state.line_width_set(width_px)
                shader.uniform_float('color',color)
                batch_item.draw(shader)
        else:
            value['batch'].draw(shader)
        if value.get('stage')=='TRANSPORT_BLOCKOUT_PENDING' and 'first_native_draw' not in value:
            value['first_native_draw']=time.perf_counter()
        if value.get('original_batch'):
            gpu.state.line_width_set(1.5)
            shader.uniform_float('color',(.15,.55,1.,1.));value['original_batch'].draw(shader)
        if value.get('invalid_batch'):
            gpu.state.line_width_set(2.0)
            shader.uniform_float('color',(1.,.12,.12,1.));value['invalid_batch'].draw(shader)
        if value.get('entry_batch'):
            gpu.state.line_width_set(2.0)
            shader.uniform_float('color',(.15,1.,.8,1.));value['entry_batch'].draw(shader)
        if value.get('affected_bounds'):
            from building_creator.core.environment import bounds_of
            a,b,c,d=bounds_of([[x,y] for box in value['affected_bounds'] for x,y in ((box[0],box[1]),(box[2],box[3]))])
            z=value.get('affected_z',0)+.1;points=[(a,b,z),(c,b,z),(c,d,z),(a,d,z)]
            shader.uniform_float('color',(1.,.6,.05,.95))
            batch_for_shader(shader,'LINES',{'pos':[p for i in range(4) for p in (points[i],points[(i+1)%4])]}).draw(shader)
    finally:
        gpu.state.line_width_set(line_width)
        gpu.state.depth_mask_set(depth_mask)
        gpu.state.depth_test_set(depth)
        gpu.state.blend_set('NONE')


def _build_layered_batches(plan, document, starters):
    import gpu
    from gpu_extras.batch import batch_for_shader
    from building_creator.core.city import footprint
    from building_creator.blender.environment_preview import (
        building_box_lines,
        building_box_triangles,
        classify_preview_layer,
        component_lines,
        component_triangles,
    )

    tris_by = {k: [] for k in ('TERRAIN', 'WATER', 'CULTIVATION', 'ROAD', 'BUILDING')}
    lines_by = {k: [] for k in ('TERRAIN', 'WATER', 'CULTIVATION', 'ROAD', 'PARCEL', 'VEGETATION', 'DETAIL', 'BUILDING')}
    all_points = []

    for item in plan.components:
        sem = item.component.get('semantic', '')
        layer = classify_preview_layer(sem)
        pts = list(component_lines(item))
        all_points.extend(pts)
        lines_by[layer].extend(pts)
        if layer in tris_by:
            tris_by[layer].extend(component_triangles(item))

    if document.data.get('coasts'):
        from building_creator.core.frames import point
        for coast in document.data['coasts'].values():
            a, b = coast['shoreline']
            length = __import__('math').dist(a, b)
            sign = 1 if coast['land_side'] == 'LEFT' else -1
            normal = [-(b[1] - a[1]) / length * sign, (b[0] - a[0]) / length * sign]
            frame = document.data['frames'][coast['frame_id']]
            for distance in (0., coast['beach_width'], -coast['shallow_width']):
                seg = [point(frame, [p[0] + normal[0] * distance, p[1] + normal[1] * distance, coast['level'] + .02]) for p in (a, b)]
                all_points.extend(seg)
                lines_by['WATER'].extend(seg)

    for item in starters:
        placement = item['placement']
        frame = document.data['frames'][placement['frame_id']] if placement.get('frame_id') else None
        shape = footprint(item['blueprint'].to_dict()['parameters'])
        b_lines = building_box_lines(placement, shape, frame)
        all_points.extend(b_lines)
        lines_by['BUILDING'].extend(b_lines)
        tris_by['BUILDING'].extend(building_box_triangles(placement, shape, frame))

    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    layered = []
    # Draw order: solid fills first (with subtle depth), then crisp color-coded outlines
    fill_specs = (
        ('TERRAIN', (0.24, 0.34, 0.25, 0.52), True),
        ('WATER', (0.10, 0.48, 0.88, 0.68), True),
        ('CULTIVATION', (0.50, 0.64, 0.22, 0.58), True),
        ('ROAD', (0.14, 0.16, 0.20, 0.86), True),
        ('BUILDING', (0.95, 0.62, 0.22, 0.78), True),
    )
    for key, color, write_depth in fill_specs:
        if tris_by[key]:
            layered.append((batch_for_shader(shader, 'TRIS', {'pos': tris_by[key]}), color, 0.0, write_depth))

    line_specs = (
        ('TERRAIN', (0.36, 0.48, 0.38, 0.10), 1.0, False),
        ('WATER', (0.38, 0.88, 1.00, 0.92), 2.0, False),
        ('CULTIVATION', (0.72, 0.86, 0.32, 0.62), 1.2, False),
        ('ROAD', (0.96, 0.84, 0.34, 0.92), 1.8, False),
        ('PARCEL', (1.00, 0.72, 0.24, 0.82), 1.6, False),
        ('VEGETATION', (0.22, 0.78, 0.34, 0.68), 1.3, False),
        ('DETAIL', (0.42, 0.88, 0.96, 0.90), 1.6, False),
        ('BUILDING', (1.00, 0.92, 0.64, 1.00), 2.4, False),
    )
    for key, color, width_px, write_depth in line_specs:
        if lines_by[key]:
            layered.append((batch_for_shader(shader, 'LINES', {'pos': lines_by[key]}), color, width_px, write_depth))

    return all_points, layered


def _preview(scene, document, starters=(),prepared_plan=None):
    if bpy.app.background:
        plan=prepared_plan or generator(document.building_id).generate(document,blockout=True)
        _previews[scene.as_pointer()]={'document':document,'blockout_plan':plan}
        return
    plan = prepared_plan or generator(document.building_id).generate(document, blockout=True)
    points, layered = _build_layered_batches(plan, document, starters)
    _line_preview(scene, points, document=document, layered_batches=layered)


def _line_preview(scene,points,**fields):
    global _handler
    import gpu
    from gpu_extras.batch import batch_for_shader
    previous=_previews.get(scene.as_pointer())
    batch=None
    if ('document' in fields and previous and previous.get('stage')=='TRANSPORT_BLOCKOUT_PENDING'
            and previous['current']()):
        from building_creator.blender.village_blockout import segment_signature
        submitted=segment_signature(previous['transport_points'])
        observed=segment_signature(points)
        matched=submitted==observed
        fields['saved_blockout_receipt']=dict(source_sha256=previous['source_sha256'],submitted_sha256=submitted,
            fresh_sha256=observed,first_native_draw=previous.get('first_native_draw'),matched=matched,
            submitted_segments=len(previous['transport_points'])//2,fresh_segments=len(points)//2)
        fields['saved_blockout_matched']=matched
        previous['saved_blockout_matched']=matched
        if matched:batch=previous['batch']
    if batch is None:
        shader=gpu.shader.from_builtin('UNIFORM_COLOR')
        batch=batch_for_shader(shader,'LINES',{'pos':points})
    value=dict(fields,batch=batch)
    if fields.get('stage')=='TRANSPORT_BLOCKOUT_PENDING':
        value['transport_points']=points
    _previews[scene.as_pointer()]=value
    if _handler is None:
        _handler=bpy.types.SpaceView3D.draw_handler_add(_draw_preview,(), 'WINDOW','POST_VIEW')
    for window in bpy.context.window_manager.windows:
        if window.scene==scene:
            for area in window.screen.areas:
                if area.type=='VIEW_3D':area.tag_redraw()
    return value


class BC_OT_environment(bpy.types.Operator):
    bl_idname = 'building_creator.environment'
    bl_label = '환경 작업'
    bl_options = {'REGISTER', 'UNDO'}
    action: EnumProperty(items=[(k,k,'') for k in ('PREVIEW','APPLY','CANCEL','HEIGHT','BRUSH','DENSITY','EXPRESSION','ROAD','CONNECT')])

    def execute(self, context):
        settings = context.scene.bc_environment
        if self.action == 'CANCEL':
            _previews.pop(context.scene.as_pointer(), None)
            from building_creator.operators.road_crossings import clear_handler
            clear_handler()
            if context.area: context.area.tag_redraw()
            return {'FINISHED'}
        if _active or settings.busy:
            return {'CANCELLED'}
        self._scene = context.scene
        self._timer = None; self._pool = None; self._guard = None; self._steps = None;self._task=None
        self._created = []; self._published = False
        try:
            old = load_environment(self._scene)
            if self.action == 'PREVIEW':
                if old:
                    raise ValueError('이미 환경이 연결되어 있습니다. 기존 환경을 편집하세요.')
                size = settings.size
                origin = tuple(self._scene.cursor.location)
                footprint = [(origin[0]+x*size/2, origin[1]+y*size/2) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))]
                from building_creator.blender.ground import decide
                if settings.ground_requested and settings.ground is None:
                    raise ValueError('지정한 지면 참조가 끊어졌습니다. 사용할 지면을 다시 연결하세요.')
                decision, items = decide(self._scene, footprint, settings.ground)
                if decision['action'] not in ('CREATE','USE'):
                    raise ValueError('기존 지면을 보존합니다: '+', '.join(decision['labels'])+
                                     ' · 사용할 지면을 지정하세요. 범위 밖이면 지면 확장 또는 다른 지면 연결이 필요합니다.')
                if settings.development_kind!='NONE':
                    if decision['action']!='CREATE':raise ValueError('선택한 환경 초안은 지정·주변 기존 지면을 자동 교체하지 않습니다.')
                    from building_creator.blender.adapters.city import load_city
                    if load_city(self._scene) is not None:raise ValueError('기존 도시 문서를 새 환경으로 교체하지 않습니다. 새 장면을 사용하세요.')
                    green_values=_district_options(settings)
                    self._old=None;self._signature=_input_signature(self._scene);self._request=(settings.development_kind,size,settings.seed,settings.expression,origin,settings.crossing_rule,green_values)
                    self._pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-environment-recipe')
                    self._task=runtime.monitor.begin(runtime.diagnostics().operation(),'환경 준비',runtime.diagnostics());self._guard=runtime.MutationGuard();self._guard.__enter__();self._steps=self._development_preview();settings.busy=True;_active.add(self)
                    if bpy.app.background:
                        for _ in self._steps:time.sleep(.001)
                        self._finish(context);return {'FINISHED'}
                    self._timer=context.window_manager.event_timer_add(.016,window=context.window);context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
                if decision['action']=='USE':
                    if settings.start=='HILLSIDE' and settings.buildings:
                        raise ValueError('외부 지면에서는 자동 평탄화·건물 생성을 하지 않습니다. 단일 구역으로 먼저 연결하세요. 편집 가능한 지면 복사 기능은 검증 중입니다.')
                    from building_creator.core.environment import EnvironmentDocument
                    from building_creator.core.values import new_id
                    candidate=next(g for g in items if g['object_id']==decision['candidates'][0])
                    gid,object_id=new_id('gnd'),new_id('groundref')
                    doc=EnvironmentDocument().edited(lambda d:d['grounds'].__setitem__(gid,
                        {'kind':'EXTERNAL','object_id':object_id,'bounds':candidate['bounds'],'extensions':{}}))
                    _preview(self._scene,doc)
                    _previews[self._scene.as_pointer()]['external_bindings']={object_id:candidate['object']}
                    _previews[self._scene.as_pointer()].update(city=None,starters=[],input_hash=_input_signature(self._scene))
                    settings.message='외부 지면 연결 미리보기 · 원본 메시·재질·컬렉션 유지'
                    return {'FINISHED'}
                doc = hillside(size, origin, settings.seed,expression=settings.expression,road=settings.roads)
                if not settings.vegetation:
                    doc = doc.edited(lambda d: d['vegetation'].clear())
                doc,city,items=_starter_proposal(self._scene,doc)
                _preview(self._scene, doc,items)
                _previews[self._scene.as_pointer()].update(city=city,starters=items,input_hash=_input_signature(self._scene))
                settings.message = '블록아웃 미리보기 · 확정 전에는 장면 데이터가 변경되지 않습니다.'
                if context.area: context.area.tag_redraw()
                return {'FINISHED'}
            if self.action == 'APPLY':
                preview = _previews.get(self._scene.as_pointer())
                if preview and preview.get('owner') in ('VILLAGE','GROUND'):
                    raise ValueError('마을 추가 확정 버튼을 사용하세요. 건물 설계를 함께 반영해야 합니다.')
                if old or not preview:
                    raise ValueError('먼저 지면 확인 및 블록아웃 미리보기를 실행하세요.')
                desired = preview['document']
                self._development_start=bool(preview.get('development_kind'))
                if preview.get('input_hash') and preview['input_hash']!=_input_signature(self._scene):
                    raise ValueError('시작 설정이 변경되었습니다. 블록아웃 미리보기를 다시 확인하세요.')
                if 'starters' in preview:
                    self._starter_city=preview['city'];self._starters=preview['starters']
                else:
                    desired,self._starter_city,self._starters=_starter_proposal(self._scene,desired)
                self._external_bindings=preview.get('external_bindings',{})
            elif self.action == 'EXPRESSION':
                if not old:
                    raise ValueError('먼저 환경을 생성하세요.')
                owner = settings.village_selection_id or settings.village
                desired = apply_expression(old, owner, settings.expression)
            else:
                if not old: raise ValueError('먼저 환경을 생성하세요.')
                from building_creator.blender.property_groups.environment import target_ground
                if self.action=='CONNECT' and settings.use_parcel:
                    from building_creator.core.parcels import available
                    gid=available(old.data,settings.parcel_selection_id)['ground_id']
                else:gid=target_ground(self._scene,old)
                if not gid: raise ValueError('외부 지면은 자동으로 수정하지 않습니다.')
                if self.action=='BRUSH':
                    expected,desired=_edits.pop(self._scene.as_pointer())
                    if old.hash!=expected:raise ValueError('브러시 도중 환경이 변경되었습니다. 현재 획을 다시 적용하세요.')
                elif self.action == 'HEIGHT':
                    desired = height_stroke(old, gid, self._scene.cursor.location, settings.radius, settings.amount)
                elif self.action == 'DENSITY':
                    if 'frozen_points' in old.data['vegetation'].get(gid,{}):
                        raise ValueError('저장된 식생 위치를 보존 중입니다. 밀도 재분포는 아직 지원하지 않습니다.')
                    desired = old.edited(lambda d: d['vegetation'].setdefault(gid, {}).update(density=settings.density))
                elif self.action == 'ROAD':
                    rid = next((rid for rid,r in old.data['roads'].items() if r['ground_id']==gid), None)
                    if not rid: raise ValueError('편집할 도로가 없습니다.')
                    desired = road_edit(old, rid, width=settings.road_width)
                else:
                    desired = old
            self._old, self._desired = old, desired
            self._task = runtime.monitor.begin(runtime.diagnostics().operation(), '환경 생성·편집', runtime.diagnostics())
            self._guard = runtime.MutationGuard(); self._guard.__enter__()
            self._steps = self._run(settings)
            settings.busy = True
            if bpy.app.background:
                for _ in self._steps: pass
                self._finish(context)
                return {'FINISHED'}
            self._timer = context.window_manager.event_timer_add(.016, window=context.window)
            context.window_manager.modal_handler_add(self); _active.add(self)
            return {'RUNNING_MODAL'}
        except Exception as exc:
            settings.message = str(exc); self.report({'WARNING'}, str(exc))
            if self._task:self._task.finish('CANCELLED' if self._task.cancelled.is_set() else 'FAILED',str(exc))
            self._finish(context)
            return {'CANCELLED'}

    def _development_preview(self):
        def prepare():
            from building_creator.generators.valley import valley
            from building_creator.generators.sea import sea
            from building_creator.generators.mountain import mountain
            from building_creator.generators.countryside import countryside,farmstead
            from building_creator.generators.districts import commercial,commercial_buildings,green,industrial,industrial_buildings
            from building_creator.generators.environment import EnvironmentGenerator
            from building_creator.core.city import CityDocument
            kind,size,seed,expression,origin,infrastructure,green_values=self._request
            recipe_values=dict(green_values);factory_offset=recipe_values.pop('factory_offset',0.) if kind=='INDUSTRIAL' else 0.
            doc={'VALLEY':valley,'SEA':sea,'MOUNTAIN':mountain,'COUNTRYSIDE':countryside,'COMMERCIAL':commercial,'GREEN':green,'INDUSTRIAL':industrial}[kind](size=size,seed=seed,expression=expression,**({'infrastructure':infrastructure} if kind in ('COMMERCIAL','INDUSTRIAL') else {}),**({'origin':origin} if kind=='INDUSTRIAL' else {}),**recipe_values)
            doc=doc.edited(lambda d:[f.update(origin=list(origin)) for f in d['frames'].values()])
            city=CityDocument().edited(lambda d:d.update(version='1.2.0'))
            items=[]
            if kind=='COUNTRYSIDE':doc,city,items=farmstead(doc)
            if kind=='COMMERCIAL':doc,city,items=commercial_buildings(doc)
            if kind=='INDUSTRIAL':doc,city,items=industrial_buildings(doc,factory_offset=factory_offset)
            return doc,city,items,EnvironmentGenerator(_development_regions=(kind,)).generate(doc,blockout=True)
        future=self._pool.submit(prepare)
        while not future.done():
            if self._task.cancelled.is_set():raise Cancelled('환경 준비 취소')
            yield 'WAIT'
        if self._task.cancelled.is_set():raise Cancelled('환경 준비 취소')
        if self._signature!=_input_signature(self._scene) or load_environment(self._scene) is not None:raise ValueError('환경 준비 중 원본·설정이 바뀌었습니다. 다시 미리보기하세요.')
        doc,city,items,plan=future.result();_preview(self._scene,doc,items,prepared_plan=plan)
        _previews[self._scene.as_pointer()].update(city=city,starters=items,input_hash=self._signature,development_kind=self._request[0])
        self._task.finish('SUCCESS');self._scene.bc_environment.message='환경 미리보기 · 지형·물·도로·식생은 확정에서 실제 실현'

    def _run(self, settings):
        if self.action=='APPLY' and self._starters:
            yield from self._run_with_sources(settings)
        else:
            yield from self._apply_steps(settings)

    @owned_steps
    def _run_with_sources(self, settings):
        from building_creator.blender.adapters.city import discard_source
        from building_creator.blender.village_runtime import cleanup_new_unused, inventory
        before=inventory()
        try:
            yield from self._apply_steps(settings)
        finally:
            if not self._published:
                for bid in self._created:
                    discard_source(bid)
                cleanup_new_unused(before)

    def _apply_steps(self, settings):
        from building_creator.blender.adapters.city import load_city, create_source
        from building_creator.blender.adapters.execution import BlenderExecutionAdapter
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        from building_creator.application.services.environment_city import execute_steps
        from building_creator.core.city import CityDocument, placement, footprint
        from building_creator.profiles.authoring import create_blueprint
        from building_creator.profiles.architecture import style_parameters
        from building_creator.application.services.building import BuildingService
        old_city = load_city(self._scene)
        city = (getattr(self,'_starter_city',None) if self.action=='APPLY' else None) or old_city or CityDocument()
        env = self._desired
        from building_creator.blender.property_groups.environment import target_ground
        if self.action=='CONNECT' and self._scene.bc_environment.use_parcel:
            from building_creator.core.parcels import available
            gid=available(env.data,self._scene.bc_environment.parcel_selection_id)['ground_id']
        elif self.action != 'EXPRESSION':
            gid = target_ground(self._scene,env)
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='bc-environment-plan')
        if self.action == 'APPLY' and self._starters:
            city=self._starter_city
            from building_creator.blender.adapters.assets import registry,source_snapshot_steps
            assets=registry();captures=source_snapshot_steps(assets)
            while True:
                try:next(captures);yield
                except StopIteration as done:snapshots=done.value;break
            for item in self._starters:
                if self._task.cancelled.is_set(): raise Cancelled('환경 생성 취소')
                blueprint=item['blueprint']
                self._task.report('COMPILE', label=item['name'])
                future = self._pool.submit(BuildingService(None, runtime.diagnostics(),assets=assets,
                    asset_realizations=snapshots).prepare, blueprint)
                while not future.done(): yield 'WAIT'
                bp, plan, changes = future.result()
                source = create_source(bp.building_id); self._created.append(bp.building_id)
                yield from BuildingTransaction(BlenderExecutionAdapter(source), runtime.diagnostics()).execute_steps(
                    bp, None, plan, changes, self._task.context.child(building_id=bp.building_id),
                    cancelled=self._task.cancelled.is_set, progress=self._task.report)
        elif self.action == 'CONNECT':
            from building_creator.operators.city import selected, shapes
            obj = selected(bpy.context)
            if obj is None: raise ValueError('도시 건물 하나를 선택하세요.')
            pid = obj['bc_city_placement_id']
            env, city = connect_placement(env, city, pid, shapes(self._scene)[obj['bc_city_design_id']], gid,
                                          follow=self._scene.bc_city.follow_terrain,
                                          parcel_id=self._scene.bc_environment.parcel_selection_id if self._scene.bc_environment.use_parcel else None)
        self._task.report('PLAN', label='변경된 지형·식생 타일')
        from building_creator.blender.environment_runtime import prepare_environment,remember
        previous_plan=load_environment_plan(self._scene)
        future = self._pool.submit(prepare_environment,env,self._old,previous_plan)
        while not future.done(): yield 'WAIT'
        plan,planner = future.result()
        if self._task.cancelled.is_set(): raise Cancelled('환경 생성 취소')
        if city.data['designs'] or self.action=='APPLY' and getattr(self,'_development_start',False):
            adapter=EnvironmentCityAdapter(self._scene, city.building_id)
            adapter.environment.external_bindings=getattr(self,'_external_bindings',{})
            yield from execute_steps(adapter, runtime.diagnostics(),
                self._old, env, old_city, city, load_environment_plan(self._scene), plan,
                cancelled=self._task.cancelled.is_set, progress=self._task.report)
        else:
            from building_creator.core.contracts.generation import PlanDiffService
            previous = load_environment_plan(self._scene)
            adapter=EnvironmentAdapter(self._scene)
            adapter.external_bindings=getattr(self,'_external_bindings',{})
            adapter.ground_document=env;adapter.ground_plan=plan
            changes=PlanDiffService().diff(previous,plan);adapter.configure_changes(changes)
            yield from BuildingTransaction(adapter, runtime.diagnostics()).execute_steps(
                env, previous, plan, changes, self._task.context,
                cancelled=self._task.cancelled.is_set, progress=self._task.report)
        self._published = True
        remember(env,planner)
        _previews.pop(self._scene.as_pointer(), None)
        from building_creator.operators.road_crossings import clear_handler
        clear_handler()
        from building_creator.blender import city_catalog
        city_catalog.invalidate()
        self._task.finish('SUCCESS')
        self._scene.bc_environment.message = '환경 반영 완료 · '+str(generator(env.building_id).metrics['terrain_generated'])+'개 지형 타일 갱신'

    def modal(self, context, event):
        if event.type == 'ESC' and event.value == 'PRESS':
            self._task.request_cancel(); return {'RUNNING_MODAL'}
        if event.type != 'TIMER': return {'PASS_THROUGH'}
        started = time.monotonic()
        try:
            while True:
                step = next(self._steps)
                if step == 'WAIT' or time.monotonic() - started >= 0.04:
                    break
        except StopIteration:
            self._finish(context); return {'FINISHED'}
        except Exception as exc:
            self._scene.bc_environment.message = str(exc)
            self._task.finish('CANCELLED' if self._task.cancelled.is_set() else 'FAILED', str(exc))
            self.report({'WARNING'},str(exc)); self._finish(context); return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        if self._pool: self._pool.shutdown(wait=self.action=='PREVIEW', cancel_futures=True); self._pool = None
        if self._guard: self._guard.__exit__(None,None,None); self._guard = None
        if self._timer: context.window_manager.event_timer_remove(self._timer); self._timer = None
        self._scene.bc_environment.busy = False
        _active.discard(self)

    def cancel(self, context):
        self._task.request_cancel()
        if self._steps:
            try:
                for _ in self._steps: pass  # Finish the transaction's rollback before load/save/undo.
            except Exception: pass
        self._finish(context)


CLASSES = (BC_OT_environment,)
