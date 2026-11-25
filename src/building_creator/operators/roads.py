"""Road previews and combined transactional publication."""
import bpy
from building_creator.blender import runtime
_active=set();_drafts={}

def clear(scene):
    from building_creator.operators.environment import _previews
    _drafts.pop(scene.as_pointer(),None)
    if _previews.get(scene.as_pointer(),{}).get('owner')=='ROAD':_previews.pop(scene.as_pointer())
    from building_creator.operators.parcels import clear_handler
    clear_handler()

def cancel_all():
    for op in tuple(_active):op.cancel(bpy.context)
    for scene in bpy.data.scenes:clear(scene)

def preview(scene,p):
    from building_creator.operators import environment
    from building_creator.core.frames import point
    from building_creator.core.roads import strip_polygons
    from building_creator.blender.adapters.environment import load_environment
    if p['report'].get('junction_id'):
        from building_creator.operators.road_junctions import preview as connected_preview
        connected_preview(scene,p)
        environment._previews[scene.as_pointer()]['owner']='ROAD'
        return
    if bpy.app.background:
        environment._previews[scene.as_pointer()]={'owner':'ROAD'};return
    import gpu
    from gpu_extras.batch import batch_for_shader
    env=load_environment(scene);batches=[]
    for road in (p['report']['before'],None if p['report']['action']=='UNJOIN' else p['report']['after']):
        lines=[]
        if road is None:batches.append(lines);continue
        frame=env.data['frames'][road['frame_id']]
        try:polys=[[[*q,.18] for q in poly] for poly in strip_polygons(road)]
        except ValueError:polys=[road['points']]
        for poly in polys:
            world=[point(frame,q) for q in poly]
            for a,b in zip(world,world[1:]+world[:1]):lines.extend((a,b))
        from building_creator.core.road_curves import evaluated,segments,controls
        world=[point(frame,q) for q in evaluated(road)['points']]
        for a,b in zip(world,world[1:]):lines.extend(([a[0],a[1],a[2]+.25],[b[0],b[1],b[2]+.25]))
        for x,y,z in [point(frame,q) for q in road['points']]:lines.extend(([x-.4,y,z+.3],[x+.4,y,z+.3],[x,y-.4,z+.3],[x,y+.4,z+.3]))
        for sid in segments(road):
            i=road['segment_ids'].index(sid);a,b=controls(road,sid)
            for start,end in ((road['points'][i],a),(road['points'][i+1],b)):
                for q in (start,end):
                    x,y,z=point(frame,q);lines.extend(([x-.25,y,z+.35],[x+.25,y,z+.35],[x,y-.25,z+.35],[x,y+.25,z+.35]))
                lines.extend([point(frame,q) for q in (start,end)])
        batches.append(lines)
    shader=gpu.shader.from_builtin('UNIFORM_COLOR')
    make=lambda lines:batch_for_shader(shader,'LINES',{'pos':lines})
    value={'owner':'ROAD','batch':make([] if p['blocked'] else batches[1]),'original_batch':make(batches[0])}
    if p['blocked']:value['invalid_batch']=make(batches[1])
    environment._previews[scene.as_pointer()]=value
    if not bpy.app.background and environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type=='VIEW_3D':a.tag_redraw()

class BC_OT_road(bpy.types.Operator):
    bl_idname='building_creator.road_edit';bl_label='기존 도로 편집';bl_options={'REGISTER','UNDO'}
    action:bpy.props.EnumProperty(items=[(x,x,'') for x in ('LOAD','CURSOR','CURSOR_END','PREVIEW','APPLY','CANCEL')])
    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():return {'CANCELLED'}
        self.scene=context.scene;self._timer=None;self._guard=None;self._steps=None;self._task=None
        try:
            from building_creator.blender import road_runtime as rr
            from building_creator.blender.adapters.environment import load_environment
            s=self.scene.bc_environment
            if self.action=='CANCEL':clear(self.scene);s.message='도로 미리보기 취소 · 문서·자원 유지';return {'FINISHED'}
            if self.action=='CURSOR':s.road_position=self.scene.cursor.location;return {'FINISHED'}
            if self.action=='CURSOR_END':s.road_end_position=self.scene.cursor.location;return {'FINISHED'}
            if self.action=='LOAD':
                from building_creator.core.roads import identities
                from building_creator.core.frames import point
                env=load_environment(self.scene);r=env.data['roads'].get(s.road_selection_id)
                if not r:raise ValueError('기존 도로를 명시적으로 선택하세요.')
                pts,segs=identities(r,s.road_selection_id);s.road_edit_width=r['width'];s.road_edit_sidewalk=r.get('sidewalk',0)
                from building_creator.core.road_lanes import layout
                lanes=layout(r) or {'count':2,'forward':1,'forward_side':'RIGHT'}
                s.road_lane_count=lanes['count'];s.road_lane_forward=lanes['forward'];s.road_lane_side=lanes['forward_side']
                if s.road_point_id not in pts:s.road_point_id=pts[0]
                if s.road_segment_id not in segs:s.road_segment_id=segs[0]
                from building_creator.core.road_curves import controls
                a,b=controls({**r,'point_ids':pts,'segment_ids':segs},s.road_segment_id)
                s.road_handle_start=point(env.data['frames'][r['frame_id']],a);s.road_handle_end=point(env.data['frames'][r['frame_id']],b)
                s.road_position=point(env.data['frames'][r['frame_id']],r['points'][pts.index(s.road_point_id)])
                s.message='선택 제어점·폭 읽기 완료 · 소유 구역은 명시적으로 지정하세요.';return {'FINISHED'}
            from building_creator.operators.environment import _previews
            if self.action=='PREVIEW':
                if self.scene.as_pointer() in _previews and _previews[self.scene.as_pointer()].get('owner')!='ROAD':raise ValueError('다른 미리보기를 먼저 확정·취소하세요.')
                clear(self.scene);p=None
            else:
                p=_drafts.get(self.scene.as_pointer())
                if not p or p['blocked']:raise ValueError('유효한 도로 미리보기를 먼저 확인하세요.')
                # No scene mutation precedes commit_steps' fresh pre-snapshot
                # validation. Enter the monitored/cancellable flow before it.
            self._proposal=p
            self._task=runtime.monitor.begin(runtime.diagnostics().operation(),'도로 '+self.action,runtime.diagnostics())
            self._guard=runtime.MutationGuard();self._guard.__enter__();self._steps=self._run();s.busy=True;_active.add(self)
            if bpy.app.background:
                for _ in self._steps:pass
                self._finish(context,'SUCCESS');return {'FINISHED'}
            self._timer=context.window_manager.event_timer_add(.016,window=context.window);context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
        except Exception as exc:self._finish(context,'FAILED',str(exc));self.report({'WARNING'},str(exc));return {'CANCELLED'}
    def _run(self):
        if self.action=='PREVIEW':
            from building_creator.blender.road_runtime import proposal_steps
            p=yield from proposal_steps(self.scene,self._task.cancelled.is_set)
            from building_creator.application.services.transaction import Cancelled
            if self._task.cancelled.is_set():raise Cancelled('도로 미리보기 취소')
            _drafts[self.scene.as_pointer()]=p;preview(self.scene,p);self._proposal=p
            return
        from building_creator.blender.village_runtime import commit_steps
        from building_creator.blender.adapters.environment import load_environment
        from building_creator.blender.adapters.city import load_city
        p=self._proposal
        yield from commit_steps(self.scene,p.get('source_environment') or load_environment(self.scene),p['environment'],p.get('source_city') or load_city(self.scene),p['city'],input_validator=p['validate'],cancelled=self._task.cancelled.is_set,progress=self._task.report,prepared_environment=p.get('preparation'))
        if p['report']['action'] in ('CREATE','JOIN','RESTORE'):
            self.scene.bc_environment.road_selection_id=p['report']['road_id']
        elif p['report']['action']=='UNJOIN':self.scene.bc_environment.road_selection_id=''
        self.scene.bc_environment.road_via_points=''
        self.scene.bc_environment.road_connect_segment_b_index=0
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
        self.scene.bc_environment.busy=False
        p=getattr(self,'_proposal',None)
        self.scene.bc_environment.message=error or (('도로 편집 차단 · '+' / '.join(p['report']['reasons']) if p and p['blocked'] else '도로 미리보기 · 원본·결과 경계와 영향 ID·지면 변화를 확인하세요.') if outcome=='SUCCESS' and self.action=='PREVIEW' else '도로 편집 반영 · 기존 필지·건물·식생 유지' if outcome=='SUCCESS' else '도로 계산 취소 · 문서·자원 유지')
    def cancel(self,context):
        if self._task:self._task.request_cancel()
        if self._steps:
            try:
                for _ in self._steps:pass
            except Exception:pass
        self._finish(context,'CANCELLED','도로 편집 취소 · 문서·자원 복원')

CLASSES=(BC_OT_road,)
