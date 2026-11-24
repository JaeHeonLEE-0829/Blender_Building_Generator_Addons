"""Explicit movement UI; existing combined transaction and rollback."""
import bpy
from building_creator.blender import runtime
_active=set();_drafts={}
def clear(scene):
    from building_creator.operators.environment import _previews
    _drafts.pop(scene.as_pointer(),None)
    if _previews.get(scene.as_pointer(),{}).get('owner')=='MOVEMENT':_previews.pop(scene.as_pointer())
    from building_creator.operators.parcels import clear_handler
    clear_handler()
def cancel_all():
    for op in tuple(_active):op.cancel(bpy.context)
    for scene in bpy.data.scenes:clear(scene)
def preview(scene,p):
    from building_creator.operators import environment
    if bpy.app.background:environment._previews[scene.as_pointer()]={'owner':'MOVEMENT'};return
    from building_creator.blender.adapters.environment import load_environment
    from building_creator.core.frames import point
    from building_creator.core.fences import layout
    import gpu
    from gpu_extras.batch import batch_for_shader
    env=load_environment(scene);shader=gpu.shader.from_builtin('UNIFORM_COLOR');batches=[]
    for data in (p['report']['before'],p['report']['after']):
        lines=[]
        if data:
            parcel=data['parcel'];frame=env.data['frames'][parcel['frame_id']]
            polygons=[*[v['polygon'] for v in data.get('parcels',{'primary':parcel}).values()],*[s['polygon'] for s in data['sites'].values()]]
            for poly in polygons:
                for a,b in zip(poly,poly[1:]+poly[:1]):lines.extend(point(frame,[*q,.25]) for q in (a,b))
            for site in data['sites'].values():
                path=site.get('access',[])
                for a,b in zip(path,path[1:]):lines.extend(point(frame,[q[0],q[1],q[2]+.15]) for q in (a,b))
                from building_creator.core.access_surface import profile
                if profile(site) is not None:
                    from building_creator.core.access import clearance
                    for poly in clearance(site):
                        for a,b in zip(poly,poly[1:]+poly[:1]):lines.extend(point(frame,[*q[:2],site['height']+.3]) for q in (a,b))
                    from building_creator.core.vehicle_entry import derived
                    entry=derived(env.data,site)
                    if entry:
                        for poly in (entry['paving_polygon'],entry['clearance_polygon'],entry['straight_clearance_polygon']):
                            for a,b in zip(poly,poly[1:]+poly[:1]):lines.extend(point(frame,[*q[:2],site['height']+.35]) for q in (a,b))
                        stop=entry['rear_stop']
                        for delta in ((.5,0),(0,.5)):
                            lines.extend(point(frame,[stop[0]+sign*delta[0],stop[1]+sign*delta[1],site['height']+.4]) for sign in (-1,1))
        batches.append(batch_for_shader(shader,'LINES',{'pos':lines}))
    value={'owner':'MOVEMENT','original_batch':batches[0],'batch':batches[1]}
    if p['blocked']:value['invalid_batch']=batches[1]
    environment._previews[scene.as_pointer()]=value
    if environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
    for area in bpy.context.screen.areas:area.tag_redraw()
class BC_OT_parcel_movement(bpy.types.Operator):
    bl_idname='building_creator.parcel_movement';bl_label='집만 / 필지 전체 이동';bl_options={'REGISTER','UNDO'}
    action:bpy.props.EnumProperty(items=[(x,x,'') for x in ('LOAD','LOAD_CONNECTION','GROUP_ADD','GROUP_REMOVE','GROUP_CLEAR','PREVIEW','APPLY','CANCEL','LOAD_ACCESS','LOAD_ACCESS_SURFACE')])
    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():return {'CANCELLED'}
        self.scene=context.scene;self._timer=None;self._guard=None;self._steps=None;self._task=None
        try:
            from building_creator.blender import parcel_movement as rr
            from building_creator.blender.adapters.environment import load_environment
            s=self.scene.bc_environment
            if self.action=='CANCEL':clear(self.scene);s.message='집·필지 이동 미리보기 취소 · 문서·자원 유지';return {'FINISHED'}
            if self.action=='LOAD_ACCESS_SURFACE':
                from building_creator.core.access_surface import profile,end_index
                env=load_environment(self.scene);site=env.data['sites'].get(s.reconnect_site_id)
                if not site or site.get('parcel_id')!=s.move_parcel_id:raise ValueError('명시적으로 선택한 필지의 기존 대지를 선택하세요.')
                value=profile(site)
                if value is None:raise ValueError('기존 차량 포장 기록이 없습니다. 끝점·대문·폭·전환 길이를 직접 선택하세요.')
                s.access_vehicle_width=value['width'];s.access_vehicle_transition=value['transition_length'];s.access_vehicle_end=end_index(site)+1;s.reconnect_gate_id=value['gate_id']
                s.access_surface_action='KEEP'
                if value.get('entry_turn'):s.access_entry_radius=value['entry_turn']['radius'];s.access_entry_arrival=value['entry_turn']['arrival']
                s.message='기존 차량 포장 값 읽기 · 문서·경로·ID는 유지';return {'FINISHED'}
            if self.action=='LOAD_ACCESS':
                from building_creator.core.frames import point
                env=load_environment(self.scene);site=env.data['sites'].get(s.reconnect_site_id)
                if not site or site.get('parcel_id')!=s.move_parcel_id:raise ValueError('명시적으로 선택한 필지의 기존 진입 site를 선택하세요.')
                index=s.access_index-1
                if not 0<=index<len(site.get('access',[])):raise ValueError('기존 진입 제어점 번호가 범위 밖입니다.')
                s.access_position=point(env.data['frames'][site['frame_id']],site['access'][index]);s.message='기존 진입 점의 월드 XYZ 값 읽기 · 문서·ID·경로는 유지';return {'FINISHED'}
            if self.action in ('GROUP_ADD','GROUP_REMOVE','GROUP_CLEAR'):
                import json
                env=load_environment(self.scene);ids=json.loads(s.move_group_ids)
                if self.action=='GROUP_CLEAR':ids=[]
                elif self.action=='GROUP_ADD':
                    if s.move_parcel_id not in env.data['parcels']:raise ValueError('추가할 기존 필지를 먼저 선택하세요.')
                    if s.move_parcel_id not in ids:ids.append(s.move_parcel_id)
                elif s.move_parcel_id in ids:ids.remove(s.move_parcel_id)
                clear(self.scene);s.move_group_ids=json.dumps(sorted(ids));s.message='명시적 공동 이동 대상 '+str(len(ids))+'개 · 공유 담장 양쪽 포함 여부는 미리보기에서 검사합니다.';return {'FINISHED'}
            if self.action=='LOAD_CONNECTION':
                from building_creator.core.road_frontage import KEY,resolve
                from building_creator.core.roads import identities
                import math
                env=load_environment(self.scene);parcel=env.data['parcels'].get(s.move_parcel_id)
                if not parcel:raise ValueError('기존 필지를 먼저 명시적으로 선택하세요.')
                f=parcel.get('extensions',{}).get(KEY)
                if not f:raise ValueError('기존 전면 참조가 없습니다. 도로·구간·진입 대상을 직접 선택하세요.')
                road=env.data['roads'].get(f['road_id']);index=resolve(road,f)
                s.reconnect_road_id=f['road_id'];s.reconnect_segment_id=identities(road,f['road_id'])[1][index]
                sites=[k for k,v in env.data['sites'].items() if v.get('parcel_id')==s.move_parcel_id]
                if len(sites)==1:s.reconnect_site_id=sites[0]
                s.reconnect_gate_id=next((v['gate']['gate_id'] for v in env.data.get('fences',{}).values() if v.get('gate',{}).get('site_id')==s.reconnect_site_id),'')
                from building_creator.core.road_frontage import CURVED_VERSION
                if f['version']==CURVED_VERSION:
                    from building_creator.core.curve_frontage import edge_station
                    s.reconnect_along=edge_station(road,index,f['side'],f['entry']['road_edge'])
                else:
                    a,b=road['points'][index:index+2];u=[(b[i]-a[i])/math.dist(a[:2],b[:2]) for i in (0,1)]
                    s.reconnect_along=sum((f['entry']['road_edge'][i]-a[i])*u[i] for i in (0,1))
                s.message='기존 연결 값 표시 · 새 도로/구간/site/대문과 접속 위치를 명시적으로 확인하세요.';return {'FINISHED'}
            if self.action=='LOAD':
                from building_creator.operators.city import selected
                from building_creator.blender.adapters.city import load_city
                obj=selected(context)
                if obj is None:raise ValueError('기존 건물 인스턴스를 뷰포트에서 선택하세요.')
                city=load_city(self.scene);pid=obj['bc_city_placement_id'];site=load_environment(self.scene).data['sites'].get(city.data['placements'][pid].get('site_id'))
                if not site or not site.get('parcel_id'):raise ValueError('필지에 연결된 건물을 선택하세요.')
                s.move_placement_id=pid;s.move_parcel_id=site['parcel_id'];s.message='기존 건물·필지 참조 읽기';return {'FINISHED'}
            from building_creator.operators.environment import _previews
            if self.action=='PREVIEW':
                if self.scene.as_pointer() in _previews and _previews[self.scene.as_pointer()].get('owner')!='MOVEMENT':raise ValueError('다른 미리보기를 먼저 확정·취소하세요.')
                clear(self.scene);p=rr.proposal(self.scene);_drafts[self.scene.as_pointer()]=p;preview(self.scene,p)
                s.message=('집·필지 이동 편집 차단 · ' + ' / '.join(p['report']['reasons'])) if p['blocked'] else '집·필지 이동 미리보기 · 원본·결과 경계와 영향 ID·지면 변화를 확인하세요.'
                return {'FINISHED'}
            p=_drafts.get(self.scene.as_pointer())
            if not p or p['blocked']:raise ValueError('유효한 집·필지 이동 미리보기를 먼저 확인하세요.')
            p['validate']();self._proposal=p
            self._task=runtime.monitor.begin(runtime.diagnostics().operation(),'필지 '+p['report']['action'],runtime.diagnostics())
            self._guard=runtime.MutationGuard();self._guard.__enter__();self._steps=self._run();s.busy=True;_active.add(self)
            if bpy.app.background:
                for _ in self._steps:pass
                self._finish(context,'SUCCESS');return {'FINISHED'}
            self._timer=context.window_manager.event_timer_add(.016,window=context.window);context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
        except Exception as exc:self._finish(context,'FAILED',str(exc));self.report({'WARNING'},str(exc));return {'CANCELLED'}
    def _run(self):
        from building_creator.blender.village_runtime import commit_steps
        from building_creator.blender.adapters.environment import load_environment
        from building_creator.blender.adapters.city import load_city
        p=self._proposal
        yield from commit_steps(self.scene,load_environment(self.scene),p['environment'],load_city(self.scene),p['city'],input_validator=p['validate'],cancelled=self._task.cancelled.is_set,progress=self._task.report)
        clear(self.scene)
    def modal(self,context,event):
        from building_creator.ui.preset_browser import captures_event
        if event.type!='TIMER' and captures_event(context,event):return {'PASS_THROUGH'}
        if event.type=='ESC' and event.value=='PRESS':self._task.request_cancel();return {'RUNNING_MODAL'}
        if event.type!='TIMER' or getattr(event,'timer',self._timer)!=self._timer:return {'PASS_THROUGH'}
        try:next(self._steps)
        except StopIteration:self._finish(context,'SUCCESS');return {'FINISHED'}
        except Exception as exc:self._finish(context,'CANCELLED' if self._task.cancelled.is_set() else 'FAILED',str(exc));return {'CANCELLED'}
        return {'RUNNING_MODAL'}
    def _finish(self,context,outcome,error=''):
        _active.discard(self)
        if self._task:self._task.finish(outcome,error)
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
        if self._guard:self._guard.__exit__(None,None,None);self._guard=None
        if outcome!='SUCCESS':clear(self.scene)
        self.scene.bc_environment.busy=False;self.scene.bc_environment.message=error or '집·필지 이동 편집 반영 · 기존 필지·건물·식생 유지'
    def cancel(self,context):
        if self._task:self._task.request_cancel()
        if self._steps:
            try:
                for _ in self._steps:pass
            except Exception:pass
        self._finish(context,'CANCELLED','집·필지 이동 편집 취소 · 문서·자원 복원')

CLASSES=(BC_OT_parcel_movement,)
