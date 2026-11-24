"""Boundary proposals validate observed scene surfaces before publication."""
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.application.commands.regions import edit,create

def validate(scene,before,desired,report):
    from building_creator.blender.ground_sources import surface
    from building_creator.core.frames import point
    # The combined transaction still observes all real objects and reconciles.
    cache={};plan=load_environment_plan(scene)
    for change in report:
        item=desired.data['regions'][change['region_id']];gid=item['ground_id'];g=before.data['grounds'][gid]
        while g['kind']=='LINK':gid=g['target_ground_id'];g=before.data['grounds'][gid]
        if g['kind']=='TERRAIN':continue
        if gid not in cache:cache[gid]=surface(scene,before,gid,plan=plan)[0]
        poly=[point(desired.data['frames'][item['frame_id']],[*p,0])[:2] for p in item['polygon']]
        from building_creator.core.regions import triangles
        for triangle in triangles(poly):cache[gid].covered(triangle)

def proposal(scene,rid,action,index,position,target,tolerance,include_neighbors,*,ground_id=None,points=None,name='새 구역',junction_id=None):
    from building_creator.blender.road_runtime import raw,observed
    from building_creator.blender.environment_runtime import prepare_environment
    from building_creator.operators.regions import inputs
    before=load_environment(scene);city=load_city(scene)
    if before is None:raise ValueError('먼저 환경을 만드세요.')
    signature=raw(scene);settings=inputs(scene)
    if action=='CREATE':desired,town,report=create(before,city,ground_id,points,name)
    else:desired,town,report=edit(before,city,rid,action,index,position,target,tolerance,include_neighbors,junction_id=junction_id)
    validate(scene,before,desired,report)
    old_plan=load_environment_plan(scene);plan,_=prepare_environment(desired,before,old_plan)
    changed={e.component_id for e in plan.components if e.component_id not in old_plan.component_index or e.hash!=old_plan.component_index[e.component_id].hash}
    allowed={'region:'+r['region_id'] for r in report}
    if set(old_plan.component_index)-set(plan.component_index) or any(plan.component_index[cid].component['semantic'] not in allowed for cid in changed):raise ValueError('구역 작업이 기존 지형·필지·도로·대지·식생을 바꿉니다. 자동 변경하지 않습니다.')
    protected={e.component_id for e in old_plan.components if e.component['semantic'] in allowed}
    checks={'road_id':'','road_ids':[],'after':{'region_id':report[0]['region_id']},'references':[]}
    observed(scene,before,city,checks,changed|protected)
    native={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(before.building_id)}
    def guards():
        from building_creator.blender.adapters.restoration import value
        return {o.as_pointer():(value(dict(o.items())),tuple(map(tuple,o.matrix_world))) for o in EnvironmentAdapter(scene).objects(before.building_id)}
    native_guards=guards()
    def validator():
        if raw(scene)!=signature or inputs(scene)!=settings:raise ValueError('구역 미리보기 이후 문서·입력이 달라졌습니다. 다시 미리보기하세요.')
        observed(scene,before,city,checks,changed|protected)
        if native!={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(before.building_id)} or guards()!=native_guards:raise ValueError('구역 미리보기 이후 실제 환경의 속성·부착물이 달라졌습니다.')
        validate(scene,before,desired,report)
    def after_apply(adapter):
        from array import array
        from mathutils import Matrix,Euler,Vector
        if raw(scene)!=signature:raise ValueError('구역 적용 중 문서가 달라졌습니다.')
        for entry in adapter.ground_plan.components:
            g=entry.payload['geometry']
            if g['kind'] in ('ENV_GROUND_LINK','ENV_EXTERNAL'):continue
            objects=[o for o in adapter.objects(before.building_id) if o.get('bc_environment_component')==entry.component_id and o not in adapter.pending_delete]
            if len(objects)!=1:raise ValueError('실제 구역 결과가 누락·중복됐습니다: '+entry.component_id)
            obj=objects[0]
            if entry.component_id not in changed:
                if facts(obj)!=native.get(obj.as_pointer()):raise ValueError('유지할 실제 지형·도로·필지·식생이 바뀌었습니다: '+entry.component_id)
                continue
            coords=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',coords)
            expected=array('f',[v for row in g['vertices'] for v in row]);frame=g.get('frame',{'origin':[0,0,0],'yaw':0});matrix=Matrix.Translation(Vector(frame['origin']))@Euler((0,0,frame['yaw']),'XYZ').to_matrix().to_4x4()
            if coords.tobytes()!=expected.tobytes() or [list(p.vertices) for p in obj.data.polygons]!=g['faces'] or tuple(map(tuple,obj.matrix_world))!=tuple(map(tuple,matrix)):raise ValueError('실제 구역 형상이 계획과 다릅니다: '+entry.component_id)
        validate(scene,before,desired,report)
    validator.after_apply=after_apply
    return {'environment':desired,'city':town,'report':report,'validate':validator,'plan':plan}

def preview(scene,proposal):
    import bpy
    from building_creator.operators import environment
    from building_creator.generators.environment import EnvironmentGenerator
    from building_creator.core.frames import point
    document=proposal['environment'];plan=proposal.get('plan')
    if plan is None:
        generator=EnvironmentGenerator();generator.seed(load_environment(scene),load_environment_plan(scene));plan=generator.generate(document)
    points=[]
    changed={c['region_id'] for c in proposal['report']}
    for entry in plan.components:
        if entry.component['semantic'] not in {'region:'+rid for rid in changed}:continue
        g=entry.payload['geometry'];frame=g.get('frame')
        for i in range(0,len(g['vertices']),4):
            points.extend([point(frame,g['vertices'][i]),point(frame,g['vertices'][i+1])])
    value={'owner':'REGION','document':document,'report':proposal['report'],'blockout_plan':plan}
    if not bpy.app.background:
        import gpu
        from gpu_extras.batch import batch_for_shader
        shader=gpu.shader.from_builtin('UNIFORM_COLOR');value['batch']=batch_for_shader(shader,'LINES',{'pos':points})
        if environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
    environment._previews[scene.as_pointer()]=value
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type=='VIEW_3D':area.tag_redraw()
