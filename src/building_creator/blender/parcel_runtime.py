"""Parcel proposals validate actual ground coverage, then use combined transactions."""
import math
from building_creator.blender.adapters.environment import load_environment,load_environment_plan
from building_creator.blender.adapters.city import load_city
from building_creator.application.commands.parcels import edit,shape
from building_creator.core.regions import triangles
from building_creator.core.frames import point

def validate(scene,before,desired,report,adapter=None,*,attachment_plan=None):
    from building_creator.blender.ground_sources import surface
    from building_creator.blender.ground_sources import target_objects
    from building_creator.core.parcels import root
    cache={};plan=load_environment_plan(scene)
    topology=any(c['action'] in ('SPLIT','MERGE','FRONTAGE','WATER_FRONTAGE') for c in report)
    attachments=next((c['attachment_changes'] for c in report if c.get('attachment_changes')),None)
    yard_changes=next((c['yard_changes'] for c in report if c.get('yard_changes')),None)
    if yard_changes:
        from building_creator.blender.parcel_yards import validate as validate_yards
        validate_yards(scene,before,desired,yard_changes,attachment_plan,adapter)
    if attachments:
        from building_creator.blender.parcel_topology_runtime import validate_attachments
        validate_attachments(scene,before,desired,attachments,attachment_plan,adapter,validated_yards=yard_changes or ())
    referenced={r['site_id'] for c in report for r in c.get('references',[])}
    if topology:
        from building_creator.core.values import digest
        from building_creator.blender.adapters.environment import facts
        from building_creator.blender.adapters.city import CityAdapter,root_for
        from building_creator.validation.reconciliation import reconcile
        city=load_city(scene)
        if city and reconcile(city.plan(before.data.get('frames')),CityAdapter(scene).bindings(city.building_id)):
            raise ValueError('실제 건물의 사용자 직접 수정·참조를 먼저 확인하세요.')
        for change in report:
            if change['before']:
                entries=[e for e in plan.components if e.component['semantic']=='parcel:'+change['parcel_id']]
                source_objects=[o for o in scene.objects if entries and o.get('bc_environment_component')==entries[0].component_id]
                for obj in source_objects:
                    if obj.get('bc_locked') or obj.get('bc_detached'):raise ValueError('잠금·분리된 실제 필지입니다: '+change['parcel_id'])
                    if obj.parent or obj.constraints or obj.animation_data or any(k!='bc_environment_owned' for k in obj.data.keys()):
                        raise ValueError('사용자 연결·애니메이션·메시 속성을 먼저 보존하세요: '+change['parcel_id'])
                    if change['after'] is None:
                        survivor_id=next(r['parcel_id'] for r in report if r['after'])
                        survivor=next(o for o in scene.objects if any(e.component_id==o.get('bc_environment_component') and e.component['semantic']=='parcel:'+survivor_id for e in plan.components))
                        display=('show_in_front','display_type','color','hide_select','show_wire','show_all_edges','show_bounds','display_bounds_type')
                        scalar=lambda value:tuple(value) if hasattr(value,'__len__') and not isinstance(value,str) else value
                        managed={'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_parcel_boundary','bc_locked','bc_detached'}
                        differences=[k for k in obj.keys() if k not in managed]+[k for k in display if scalar(getattr(obj,k))!=scalar(getattr(survivor,k))]
                        if set(obj.users_collection)!=set(survivor.users_collection):differences.append('collections')
                        if differences:raise ValueError('제거될 필지의 사용자 속성·표시·컬렉션 연결을 먼저 보존하세요: '+change['parcel_id']+' · '+', '.join(differences))
            for ref in change.get('references',[]):
                for pid in ref['placements']:
                    obj=root_for(scene,pid)
                    if obj is None or obj.get('bc_locked') or obj.get('bc_detached'):raise ValueError('잠금·분리·누락된 실제 건물 참조: '+pid)
    for change in report:
        item=change['after'] or change['before'];gid=root(desired.data,item['ground_id']);g=desired.data['grounds'][gid]
        # Locks on dependencies matter even when their geometry is not in the diff.
        objects=list(target_objects(scene,before,gid,plan=plan))
        semantics={'region:'+item['region_id'],'parcel:'+change['parcel_id']}
        from building_creator.core.road_frontage import KEY
        if change['action']=='FRONTAGE':semantics.add('road:'+item['extensions'][KEY]['road_id'])
        if change['action']=='WATER_FRONTAGE':
            from building_creator.core.water_frontage import KEY as WATER_FRONTAGE
            identity=item['extensions'][WATER_FRONTAGE]['water_edge_id'];edge=before.data['water_edges'][identity]
            semantics.update(('water-edge:'+identity,'water-node:'+edge['source_id'],'water-node:'+edge['target_id']))
        semantics.update('site:'+sid for sid in referenced)
        ids={e.component_id for e in plan.components if e.component['semantic'] in semantics} if plan else set()
        objects.extend(o for o in scene.objects if o.get('bc_environment_id')==before.building_id and o.get('bc_environment_component') in ids)
        if any(o.get('bc_locked') or o.get('bc_detached') for o in objects):raise ValueError('잠금·분리된 실제 필지·구역·지면의 참조를 먼저 확인하세요.')
        changing={e.component_id for e in plan.components if e.component['semantic'].startswith('parcel:') and any(e.component['semantic']=='parcel:'+c['parcel_id'] for c in report)} if adapter else set()
        if topology and any(digest(facts(o))!=o.get('bc_environment_realized') for o in objects if o.get('bc_environment_id')==before.building_id and o.get('bc_environment_component') not in changing):raise ValueError('실제 필지·구역·지면·대지의 직접 수정을 먼저 확인하세요.')
        if g['kind']=='TERRAIN':continue
        if gid not in cache:cache[gid]=surface(scene,before,gid,plan=load_environment_plan(scene))
        source=before.data['grounds'][item['ground_id']]
        if topology and source['kind']=='LINK' and cache[gid][1]!=source['surface_evidence']:raise ValueError('연결한 외부 지면이 변경됐습니다. 원본을 보존하고 연결을 다시 확인하세요.')
        frame=desired.data['frames'][item['frame_id']]
        for tri in triangles(item['polygon']):cache[gid][0].covered([point(frame,p) for p in tri])
    if topology and adapter:
        from array import array
        from mathutils import Matrix,Euler,Vector
        for change in report:
            if not change['after']:continue
            entry=next(e for e in adapter.ground_plan.components if e.component['semantic']=='parcel:'+change['parcel_id'])
            matches=[o for o in scene.objects if o.get('bc_environment_id')==before.building_id and o.get('bc_environment_component')==entry.component_id and o not in adapter.pending_delete]
            if len(matches)!=1:raise ValueError('필지 결과 오브젝트가 누락·중복됐습니다.')
            obj=matches[0];g=entry.payload['geometry'];values=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',values)
            expected=array('f',[v for p in g['vertices'] for v in p]);frame=g.get('frame',{'origin':[0,0,0],'yaw':0})
            matrix=Matrix.Translation(Vector(frame['origin'])) @ Euler((0,0,frame['yaw']),'XYZ').to_matrix().to_4x4()
            if values.tobytes()!=expected.tobytes() or [list(p.vertices) for p in obj.data.polygons]!=g['faces'] or obj.matrix_world!=matrix or obj.get('bc_environment_plan_hash')!=entry.hash:
                raise ValueError('실제 필지 경계가 분할·병합 결과 계획과 일치하지 않습니다.')

def proposal_steps(scene,cancelled=lambda:False):
    """Pure source/command/plan preparation, with fresh main-thread ground queries.

    Native pre/post validation remains synchronous and authoritative. This is
    not a guarantee that every modal call or the full event loop meets150ms.
    """
    from concurrent.futures import ThreadPoolExecutor
    from building_creator.core.environment import EnvironmentDocument
    from building_creator.core.city import CityDocument
    from building_creator.application.services.parcel_proposal import FIELDS,compute
    from building_creator.application.services.main_thread_queries import MainThreadQueries
    from building_creator.application.services.prepared_environment import PreparedEnvironment
    from building_creator.application.services.transaction import Cancelled
    from building_creator.blender.environment_runtime import prepare_environment
    from building_creator.operators.parcels import inputs,state
    signature=state(scene);settings=inputs(scene);s=scene.bc_environment
    values={name:(tuple(getattr(s,name)) if name in ('parcel_center','parcel_position') else getattr(s,name)) for name in FIELDS}
    def unchanged():
        if state(scene)!=signature or inputs(scene)!=settings:raise ValueError('필지 계산 중 문서·입력이 변경됐습니다. 다시 미리보기하세요.')
    def check():
        if cancelled():raise Cancelled('필지 미리보기 취소')
        unchanged()
    def read_sources():
        return (EnvironmentDocument.loads(signature[0]) if signature[0] else None,
                CityDocument.loads(signature[1]) if signature[1] else None)
    pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-parcel-proposal')
    queries=MainThreadQueries(cancelled)
    try:
        future=pool.submit(read_sources)
        while not future.done():
            check();yield 'WAIT'
        check();before,city=future.result()
        if before is None:raise ValueError('먼저 환경과 기존 구역을 만드세요.')
        previous_plan=load_environment_plan(scene);surfaces={}
        def measure_many(gid,fid,points):
            from building_creator.blender.ground_sources import surface
            from building_creator.core.parcels import root
            check();key=root(before.data,gid)
            if key not in surfaces:surfaces[key]=surface(scene,before,key,plan=previous_plan)[0]
            frame=before.data['frames'][fid];result=[]
            for q in points:
                world=point(frame,q)
                result.append(surfaces[key](*world[:2])-frame['origin'][2])
            return result
        def work():
            queries.check()
            desired,town,report=compute(before,city,values,sample=queries)
            queries.check();plan=preparation=None
            if values['parcel_operation'] not in ('FRONTAGE','WATER_FRONTAGE'):
                plan,planner=prepare_environment(desired,before,previous_plan)
                queries.check()
                preparation=PreparedEnvironment.capture(before,desired,previous_plan,plan,planner)
            return {'environment':desired,'city':town,'report':report,'plan':plan,'preparation':preparation,'source_environment':before,'source_city':city}
        future=pool.submit(work)
        while not future.done():
            check();queries.drain(measure_many);yield 'WAIT'
        check();p=future.result()
    finally:
        queries.close();pool.shutdown(wait=False,cancel_futures=True)
    desired,report=p['environment'],p['report']
    if values['parcel_operation'] in ('FRONTAGE','WATER_FRONTAGE'):
        for r in report:
            check()
            try:validate(scene,before,desired,[r])
            except ValueError as exc:r['reasons'].append(str(exc))
        p['blocked']=any(r['reasons'] for r in report)
    else:
        check();validate(scene,before,desired,report,attachment_plan=p['plan'])
    from building_creator.core.cultivation import follows,record
    crop_edit=any(c.get('before') and record(c['before']) and (follows(c['before']) or c.get('after') and follows(c['after'])) for c in report)
    crop_guard=None
    if crop_edit:
        from building_creator.blender.coast_editor import guard,raw
        from building_creator.blender.cultivation_runtime import contacts
        from building_creator.blender.adapters.environment import EnvironmentAdapter
        from building_creator.core.values import digest
        changed=[e.component_id for e in p['plan'].components if e.component_id not in previous_plan.component_index or e.hash!=previous_plan.component_index[e.component_id].hash]
        q={'environment':desired,'city':p['city'],'plan':p['plan'],'before':raw(scene),'settings':inputs(scene),'observation':digest(EnvironmentAdapter(scene).bindings(before.building_id)),
           'report':{'region_id':report[0]['before']['region_id'],'changed_components':changed}}
        crop_guard=guard(scene,q,input_reader=inputs,native_contacts=contacts,subject='경작 필지 경계')
    def validator():
        unchanged();validate(scene,before,desired,report,attachment_plan=p['plan'])
        if crop_guard:crop_guard()
    def after_apply(adapter):
        unchanged();validate(scene,before,desired,report,adapter,attachment_plan=p['plan'])
        if crop_guard:crop_guard.after_apply(adapter)
    if crop_edit or values['parcel_operation'] in ('SPLIT','MERGE','FRONTAGE','WATER_FRONTAGE'):validator.after_apply=after_apply
    p['validate']=validator;check()
    return p


def proposal(scene):
    """Synchronous compatibility caller; the UI consumes proposal_steps modally."""
    steps=proposal_steps(scene)
    while True:
        try:next(steps)
        except StopIteration as done:return done.value


def preview(scene,proposal):
    import bpy
    from building_creator.operators import environment
    if proposal['report'][0]['action'] in ('FRONTAGE','WATER_FRONTAGE'):
        from building_creator.core.road_frontage import KEY
        if proposal['report'][0]['action']=='WATER_FRONTAGE':
            from building_creator.core.water_frontage import KEY
        points=[];invalid=[];entries=[]
        for r in proposal['report']:
            p=r['after'];frame=proposal['environment'].data['frames'][p['frame_id']];poly=p['polygon'];target=invalid if r['reasons'] else points
            for a,b in zip(poly,poly[1:]+poly[:1]):target.extend([point(frame,[*a,.18]),point(frame,[*b,.18])])
            entry=p['extensions'][KEY]['entry'];a=entry['front'];u=entry['direction'];b=[a[i]+u[i]*2 for i in (0,1)]
            for x,y in ((a,b),(b,[b[0]-u[0]*.5-u[1]*.3,b[1]-u[1]*.5+u[0]*.3]),(b,[b[0]-u[0]*.5+u[1]*.3,b[1]-u[1]*.5-u[0]*.3])):entries.extend([point(frame,[*x,.2]),point(frame,[*y,.2])])
        value={'owner':'PARCEL','document':proposal['environment'],'report':proposal['report']}
        if not bpy.app.background:
            import gpu
            from gpu_extras.batch import batch_for_shader
            shader=gpu.shader.from_builtin('UNIFORM_COLOR')
            value['batch']=batch_for_shader(shader,'LINES',{'pos':points})
            value['invalid_batch']=batch_for_shader(shader,'LINES',{'pos':invalid})
            value['entry_batch']=batch_for_shader(shader,'LINES',{'pos':entries})
            if environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
        environment._previews[scene.as_pointer()]=value
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type=='VIEW_3D':area.tag_redraw()
        return
    from building_creator.application.services.prepared_environment import PreparedEnvironment
    before=proposal.get('source_environment') or load_environment(scene);previous_plan=load_environment_plan(scene)
    if proposal.get('preparation') is None:
        from building_creator.blender.environment_runtime import prepare_environment
        plan,planner=prepare_environment(proposal['environment'],before,previous_plan)
        proposal['preparation']=PreparedEnvironment.capture(before,proposal['environment'],previous_plan,plan,planner)
        proposal['plan']=plan
    else:plan,_=proposal['preparation'].resolve(before,proposal['environment'],previous_plan)
    points=[];original=[]
    for change in proposal['report']:
        key='parcel:'+change['parcel_id']
        source=plan if change['after'] else load_environment_plan(scene)
        entry=next(e for e in source.components if e.component['semantic']==key)
        g=entry.payload['geometry'];frame=g.get('frame',{'origin':[0,0,0],'yaw':0})
        if change['after'] or change['action'] not in ('SPLIT','MERGE'):
            for i in range(0,len(g['vertices']),4):points.extend([point(frame,g['vertices'][i]),point(frame,g['vertices'][i+1])])
        if change['action'] in ('SPLIT','MERGE') and change['before']:
            old=next(e for e in load_environment_plan(scene).components if e.component['semantic']==key).payload['geometry']
            for i in range(0,len(old['vertices']),4):
                a,b=[point(old.get('frame',{'origin':[0,0,0],'yaw':0}),old['vertices'][j]) for j in (i,i+1)]
                n=max(1,math.ceil(math.dist(a,b)/.5))
                for k in range(n):
                    original.extend([[a[j]+(b[j]-a[j])*t/n for j in range(3)] for t in (k,k+.55)])
    seen_yards=set()
    from building_creator.core.yards import selected as selected_yard
    from building_creator.core.regions import on
    for change in proposal['report']:
        for yard in change.get('yard_changes',[]):
            if yard['semantic'] in seen_yards:continue
            seen_yards.add(yard['semantic']);frame=proposal['environment'].data['frames'][yard['frame_id']]
            old_yard=selected_yard(before.data['parcels'][yard['before_parcel_id']]['yard'],yard.get('source_yard_id',yard['yard_id']))
            new_yard=selected_yard(proposal['environment'].data['parcels'][yard['after_parcel_id']]['yard'],yard['yard_id'])
            for patch,lines,is_old in ((old_yard,original,True),(new_yard,points,False)):
                ring=patch['polygon'];boundary=list(zip(ring,ring[1:]+ring[:1]))
                for tri in patch['surface']:
                    for a,b in zip(tri,tri[1:]+tri[:1]):
                        if not any(on(x,y,a) and on(x,y,b) for x,y in boundary):continue
                        a,b=[point(frame,[v[0],v[1],v[2]+.12]) for v in (a,b)]
                        if is_old:
                            n=max(1,math.ceil(math.dist(a,b)/.5))
                            for k in range(n):lines.extend([[a[j]+(b[j]-a[j])*t/n for j in range(3)] for t in (k,k+.55)])
                        else:lines.extend([a,b])
    value={'owner':'PARCEL','document':proposal['environment'],'report':proposal['report'],'blockout_plan':plan}
    if not bpy.app.background:
        import gpu
        from gpu_extras.batch import batch_for_shader
        value['batch']=batch_for_shader(gpu.shader.from_builtin('UNIFORM_COLOR'),'LINES',{'pos':points})
        if original:value['original_batch']=batch_for_shader(gpu.shader.from_builtin('UNIFORM_COLOR'),'LINES',{'pos':original})
        if environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
    environment._previews[scene.as_pointer()]=value
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type=='VIEW_3D':a.tag_redraw()
