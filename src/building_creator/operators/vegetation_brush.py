"""Native cursor brush: a drag is one atomic edit; mouse motion is only a proposal."""
import math
import bpy
from bpy_extras import view3d_utils
from building_creator.blender import vegetation_runtime as vr

_brushes=set()
def cancel_all():
    for brush in tuple(_brushes):brush.cancel(bpy.context)

class BC_OT_vegetation_brush(bpy.types.Operator):
    bl_idname='building_creator.vegetation_brush';bl_label='식생 브러시 시작';bl_description='추가·제거·교체·가까운 식생 선택. 드래그 한 획은 Undo 한 번. Esc 현재 획 취소/종료'
    @classmethod
    def poll(cls,context):return context.area and context.area.type=='VIEW_3D' and context.scene.get('bc_environment_document')
    def invoke(self,context,event):
        from building_creator.operators.jobs import generation_running
        from building_creator.blender.adapters.environment import load_environment
        from building_creator.blender.property_groups.environment import target_ground
        if generation_running() or _brushes:return {'CANCELLED'}
        self.scene=context.scene;self.area=context.area;self.region=next(r for r in self.area.regions if r.type=='WINDOW');self.rv=self.area.spaces.active.region_3d
        env_doc=load_environment(self.scene)
        s=self.scene.bc_environment
        if env_doc is not None and not env_doc.read_only and s.veg_ground_id not in env_doc.data.get('grounds',{}):
            try:
                inferred_gid=target_ground(self.scene,env_doc)
                if inferred_gid:s.veg_ground_id=inferred_gid
            except Exception:
                pass
        try:self.document,self.gid=vr.target(self.scene);vr.validate(self.scene,self.document,self.gid)
        except ValueError as exc:self.report({'WARNING'},str(exc));return {'CANCELLED'}
        self.centers=[];self.point=None;self.proposal=None;self.pending=False;self.alive=True;self.error=''
        self.timer=context.window_manager.event_timer_add(.05,window=context.window);self.handler=bpy.types.SpaceView3D.draw_handler_add(self._draw,(),'WINDOW','POST_VIEW')
        if s.veg_action=='REMOVE':
            self.area.header_text_set('나무·조경 지우개 브러시 · 왼쪽 드래그로 걸리는 나무·풀·바위 제거 · Esc 종료 · 잠금 식생 유지')
        else:
            self.area.header_text_set('식생 브러시 · 왼쪽 드래그 확정 · Esc 획 취소/종료 · Ctrl Z 종료 후 장면 Undo · 보호 항목 유지')
        _brushes.add(self);context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
    def hit(self,context,event):
        if self.scene.bc_environment.veg_ground_id!=self.gid:
            self.error='지면 선택이 바뀌었습니다. Esc로 종료한 뒤 선택 지면에서 다시 시작하세요.'
            self.scene.bc_environment.message=self.error
            return None
        xy=(event.mouse_x-self.region.x,event.mouse_y-self.region.y)
        if not(0<=xy[0]<self.region.width and 0<=xy[1]<self.region.height):return None
        if any(r.type=='UI' and r.width>1 and r.x<=event.mouse_x<r.x+r.width for r in self.area.regions):return None
        from mathutils import Vector
        origin=view3d_utils.region_2d_to_origin_3d(self.region,self.rv,xy);direction=view3d_utils.region_2d_to_vector_3d(self.region,self.rv,xy)
        from building_creator.blender.ground_sources import target_objects
        from building_creator.core.parcels import root
        closest=None
        for obj in target_objects(self.scene,self.document,root(self.document.data,self.gid)):
            inverse=obj.matrix_world.inverted();start=inverse@origin;ray=inverse.to_3x3()@direction
            hit,p,n,index=obj.ray_cast(start,ray)
            if hit:
                world=obj.matrix_world@p;distance=(world-origin).dot(direction)
                if distance>=0 and (closest is None or distance<closest[0]):closest=(distance,world)
        return tuple(closest[1]) if closest else None
    def stamp(self):
        if self.point is None:return
        if self.centers and math.dist(self.centers[-1][:2],self.point[:2])<self.scene.bc_environment.veg_radius*.3:return
        self.centers.append(self.point)
        try:self.proposal=vr.proposal(self.scene,self.centers);self.error='';self.scene.bc_environment.message=vr.message(self.proposal['report'])
        except ValueError as exc:self.error=str(exc);self.proposal=None;self.scene.bc_environment.message=self.error
    def modal(self,context,event):
        from building_creator.operators import vegetation
        from building_creator.operators.jobs import generation_running
        from building_creator.ui.preset_browser import captures_event
        if context.scene!=self.scene:self.cancel(context);return {'CANCELLED'}
        if event.type=='TIMER':
            if self.pending and not self.scene.bc_environment.busy:self.pending=False;self.document=vr.target(self.scene)[0]
            return {'PASS_THROUGH'}
        if captures_event(context,event):return {'PASS_THROUGH'}
        if event.type=='ESC' and event.value=='PRESS':
            if self.pending:
                for job in tuple(vegetation._active):job._task.request_cancel()
                return {'RUNNING_MODAL'}
            if self.centers:self.centers=[];self.proposal=None;self.area.tag_redraw();return {'RUNNING_MODAL'}
            self.cancel(context);return {'FINISHED'}
        if event.ctrl and event.type=='Z' and event.value=='PRESS':self.cancel(context);return {'PASS_THROUGH'}
        if self.pending or generation_running():return {'PASS_THROUGH'}
        if event.type=='MOUSEMOVE':
            self.point=self.hit(context,event)
            if self.centers:self.stamp()
            self.area.tag_redraw();return {'RUNNING_MODAL'} if self.centers else {'PASS_THROUGH'}
        if event.type=='LEFTMOUSE' and event.value=='PRESS':
            self.point=self.hit(context,event)
            if self.point is None:return {'PASS_THROUGH'}
            self.document,self.gid=vr.target(self.scene)
            if self.scene.bc_environment.veg_action=='PICK':
                try:vr.pick(self.scene,self.point);self.scene.bc_environment.message='식생 선택 · '+self.scene.bc_environment.veg_selected[-12:]
                except ValueError as exc:self.scene.bc_environment.message=str(exc)
                self.area.tag_redraw();return {'RUNNING_MODAL'}
            self.centers=[];self.stamp();return {'RUNNING_MODAL'}
        if event.type=='LEFTMOUSE' and event.value=='RELEASE' and self.centers:
            p=self.proposal;self.centers=[];self.proposal=None
            if p:
                vegetation._incoming[self.scene.as_pointer()]=p;self.pending=bpy.ops.building_creator.vegetation(action='STROKE')=={'RUNNING_MODAL'}
            self.area.tag_redraw();return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}
    def _draw(self):
        if not self.alive or bpy.context.area!=self.area or not self.point:return
        import gpu
        from gpu_extras.batch import batch_for_shader
        shader=gpu.shader.from_builtin('UNIFORM_COLOR');radius=self.scene.bc_environment.veg_radius
        loop=[(self.point[0]+radius*math.cos(i*math.tau/64),self.point[1]+radius*math.sin(i*math.tau/64),self.point[2]+.16) for i in range(65)]
        shader.bind()
        is_erase=self.scene.bc_environment.veg_action=='REMOVE'
        ring_color=(1,.12,.08,1) if self.error else ((1,.48,.18,1) if is_erase else (.15,1,.4,1))
        shader.uniform_float('color',ring_color);batch_for_shader(shader,'LINE_STRIP',{'pos':loop}).draw(shader)
        if self.proposal:
            from building_creator.core.frames import point
            from building_creator.core.vegetation import rows,metadata
            report=self.proposal['report'];keys=set(report['added']+report['removed']+report['replaced']);env=self.proposal['environment']
            settings=env.data['vegetation'].get(self.gid,{})
            values=[(r['kind'],r['point']) for key,r in metadata(settings).get('removed',{}).items() if key in keys] if report['action']=='REMOVE' else rows(settings)
            frame=env.data['frames'][env.data['grounds'][self.gid]['frame_id']];lines=[]
            for kind,p in values:
                if p[6] not in keys:continue
                x,y,z=point(frame,p[:3]);lines.extend([(x-.2,y,z+.2),(x+.2,y,z+.2),(x,y-.2,z+.2),(x,y+.2,z+.2)])
            shader.uniform_float('color',(1,.2,.1,1) if report['action']=='REMOVE' else (.15,1,.45,1))
            if lines:batch_for_shader(shader,'LINES',{'pos':lines}).draw(shader)
    def cancel(self,context):
        if not self.alive:return
        self.alive=False;self.centers=[];self.proposal=None;_brushes.discard(self);context.window_manager.event_timer_remove(self.timer);bpy.types.SpaceView3D.draw_handler_remove(self.handler,'WINDOW');self.area.header_text_set(None);self.area.tag_redraw()

class BC_OT_quick_veg_brush(bpy.types.Operator):
    """One-click preset launcher for erasing all plants/rocks vs planting vegetation."""
    bl_idname='building_creator.quick_veg_brush'
    bl_label='빠른 식생 지우개·심기 브러시'
    bl_description='클릭 한 번으로 나무·수풀·바위 지우개 또는 심기 브러시를 바로 시작합니다'

    mode:bpy.props.EnumProperty(
        name='동작',
        items=[
            ('ERASE','나무·조경 지우개','걸리는 나무·수풀·풀·바위를 드래그해 한 번에 지웁니다'),
            ('PLANT','나무·풀 심기','선택한 나무·수풀·풀을 드래그해 심습니다'),
        ],
        default='ERASE',
    )

    @classmethod
    def poll(cls,context):
        return bool(context and context.area and context.area.type=='VIEW_3D' and context.scene and context.scene.get('bc_environment_document'))

    def invoke(self,context,event):
        from building_creator.operators import environment_brush,viewport_pick
        from building_creator.blender.adapters.environment import load_environment
        from building_creator.blender.property_groups.environment import target_ground

        environment_brush.cancel_all()
        viewport_pick.cancel_all()
        cancel_all()

        scene=context.scene
        s=scene.bc_environment
        env_doc=load_environment(scene)
        if env_doc is not None and not env_doc.read_only and s.veg_ground_id not in env_doc.data.get('grounds',{}):
            try:
                gid=target_ground(scene,env_doc)
                if gid:s.veg_ground_id=gid
            except Exception:
                pass

        if self.mode=='ERASE':
            s.veg_action='REMOVE'
            s.veg_filter='ALL'
            if s.veg_radius<4.0:
                s.veg_radius=5.0
        else:
            s.veg_action='ADD'

        return bpy.ops.building_creator.vegetation_brush('INVOKE_DEFAULT')


CLASSES=(BC_OT_vegetation_brush,BC_OT_quick_veg_brush)
