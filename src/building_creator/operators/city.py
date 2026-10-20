"""Building-sized selection, reversible commands and lightweight continuous placement."""
import json
import math
from copy import deepcopy
import bpy
from bpy.props import StringProperty,EnumProperty,FloatVectorProperty,FloatProperty
from mathutils import Vector
from building_creator.core.city import placement,corners,collisions,snap
from building_creator.blender.adapters.city import load_city,root_for,source_collection,roots
from building_creator.blender import runtime,city_catalog
from building_creator.operators.city_jobs import commit_city

_placing=set()
_keymaps=[]


def selected(context):
    obj=context.active_object
    return obj if obj and obj.get('bc_city_placement_id') and not obj.get('bc_city_preview') else None


def select_root(context,pid):
    obj=root_for(context.scene,pid)
    if obj:
        for other in context.selected_objects: other.select_set(False)
        obj.select_set(True); context.view_layer.objects.active=obj


def shapes(scene):
    return {key:item['shape'] for key,item in city_catalog.entries(scene).items() if item.get('design_id')}


def overlap_ids(scene):
    city=load_city(scene)
    if not city or city.read_only: return []
    info=shapes(scene); found=set()
    for pid,p in city.data['placements'].items():
        if p['design_id'] in info:
            other={k:v for k,v in city.data['placements'].items() if v['design_id'] in info}
            if collisions(p,info[p['design_id']],other,info,exclude=pid): found.add(pid)
    return sorted(found)


class BC_OT_city_change(bpy.types.Operator):
    bl_idname='building_creator.city_change'
    bl_label='도시 배치 변경 / City placement change'
    bl_options={'REGISTER','UNDO'}
    action: EnumProperty(items=[(k,k,'') for k in ('PLACE','MOVE','DELETE','REPLACE','DUPLICATE','ACCEPT_TRANSFORM')])
    placement_id: StringProperty()
    design_id: StringProperty()
    position: FloatVectorProperty(size=3)
    yaw: FloatProperty()
    clearance: FloatProperty(default=.5,min=0)

    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running(): return {'CANCELLED'}
        try:
            old=load_city(context.scene)
            if old is None: raise ValueError('Add a building to the catalog first')
            pid=self.placement_id or (selected(context).get('bc_city_placement_id') if selected(context) else '')
            p=None
            if self.action in ('MOVE','DELETE','REPLACE','DUPLICATE','ACCEPT_TRANSFORM'):
                if pid not in old.data['placements']: raise ValueError('Select one city building')
                p=deepcopy(old.data['placements'][pid])
            if self.action=='PLACE':
                p=placement(self.design_id,self.position,self.yaw,self.clearance); pid=p['placement_id']
            elif self.action=='MOVE':
                p.update(position=list(self.position),yaw=self.yaw)
            elif self.action=='REPLACE':
                p['design_id']=self.design_id
            elif self.action=='DUPLICATE':
                p=placement(p['design_id'],self.position,p['yaw'],p['clearance']); pid=p['placement_id']
            elif self.action=='ACCEPT_TRANSFORM':
                obj=root_for(context.scene,pid)
                position,rotation,scale=obj.matrix_world.decompose()
                angles=rotation.to_euler('XYZ')
                if max(abs(angles.x),abs(angles.y))>1e-5 or max(abs(v-1) for v in scale)>1e-5:
                    raise ValueError('도시 건물은 수평 회전과 이동만 지원합니다')
                p.update(position=list(position),yaw=angles.z)
            if p is not None and self.action!='DELETE':
                info=shapes(context.scene)
                if p['design_id'] not in info: raise ValueError('Design is not ready')
                overlap=collisions(p,info[p['design_id']],old.data['placements'],info,exclude=pid)
                if overlap and context.scene.bc_city.block_overlap:
                    raise ValueError('다른 건물과 겹칩니다 / Building footprint overlaps')
            def change(d):
                if self.action=='DELETE': del d['placements'][pid]
                else: d['placements'][pid]=p
            commit_city(context.scene,old,old.edited(change),
                        accepted_placements=(pid,) if self.action=='ACCEPT_TRANSFORM' else ())
            if self.action!='DELETE': select_root(context,pid)
            context.scene.bc_city.message='배치 완료' if self.action=='PLACE' else '변경 완료'
            self.placement_id=pid
            return {'FINISHED'}
        except Exception as exc:
            context.scene.bc_city.message=str(exc); self.report({'WARNING'},str(exc)); return {'CANCELLED'}


class BC_OT_city_action(bpy.types.Operator):
    bl_idname='building_creator.city_action'
    bl_label='도시 작업 / City action'
    bl_options={'REGISTER','UNDO'}
    action: EnumProperty(items=[(k,k,'') for k in ('ADD','REFRESH','PREPARE','REPLACE','SAVE','SELECT','THUMBNAIL')])

    def execute(self,context):
        from building_creator.operators.building import selected_id
        from building_creator.blender.adapters.execution import load_blueprint
        try:
            if self.action=='REFRESH':
                city_catalog.invalidate(); city_catalog.entries(context.scene,True); return {'FINISHED'}
            if self.action=='ADD':
                return bpy.ops.building_creator.city_prepare(mode='REGISTER',design_id=selected_id(context) or '')
            key=context.scene.bc_city.catalog
            item=city_catalog.entries(context.scene).get(key)
            if not item: raise ValueError('건물 목록에서 설계를 선택하세요')
            if item['missing']: raise ValueError('누락된 참조: '+'; '.join(item['missing']))
            if self.action=='SELECT':
                city=load_city(context.scene)
                pid=next((pid for pid,p in city.data['placements'].items() if p['design_id']==item.get('design_id')),None)
                if pid: select_root(context,pid)
            elif self.action=='THUMBNAIL':
                return bpy.ops.building_creator.city_prepare(mode='REGISTER',design_id=item.get('design_id',''))
            elif self.action=='SAVE':
                from building_creator.blender.persistence import presets
                from building_creator.application.commands.designs import capture_preset
                import shutil
                bp=load_blueprint(item.get('design_id',''))
                if not bp: raise ValueError('Prepare this design in the project first')
                path=presets.save(capture_preset(bp,item['name']))
                thumb=city_catalog.thumbnail_path(bp)
                if thumb.is_file(): shutil.copy2(thumb,path.with_suffix('.png'))
                city_catalog.invalidate(); context.scene.bc_city.message='사용자 프리셋 저장: '+path.name
            elif self.action in ('PREPARE','REPLACE'):
                obj=selected(context)
                pid=obj['bc_city_placement_id'] if self.action=='REPLACE' and obj else ''
                if self.action=='REPLACE' and not pid: raise ValueError('교체할 건물을 선택하세요')
                if not item['ready']:
                    return bpy.ops.building_creator.city_prepare(mode='PRESET',catalog_key=key,placement_id=pid)
                if self.action=='REPLACE':
                    return bpy.ops.building_creator.city_change(action='REPLACE',placement_id=pid,design_id=item['design_id'])
            return {'FINISHED'}
        except Exception as exc:
            self.report({'WARNING'},str(exc)); return {'CANCELLED'}


class BC_OT_city_edit(bpy.types.Operator):
    bl_idname='building_creator.city_edit'
    bl_label='건물 설정 편집 / Edit building design'
    scope: EnumProperty(items=[('ONE','이 건물만 변경',''),('ALL','같은 설계 전체 변경','')])
    save_before: EnumProperty(name='현재 편집 중인 변경',items=[
        ('SAVE','전체 프리셋으로 저장 후 전환',''),('DISCARD','저장하지 않고 전환','')],default='SAVE')
    preset_name: StringProperty(name='프리셋 이름',default='City design')

    def invoke(self,context,event):
        from building_creator.blender.adapters.execution import load_blueprint
        from building_creator.blender.property_groups.settings import parameter_values
        obj=selected(context)
        if not obj: return {'CANCELLED'}
        self._pid=obj['bc_city_placement_id']; self._did=obj['bc_city_design_id']
        settings=context.scene.bc_settings; old=load_blueprint(settings.building_id)
        self._pending=None
        if old:
            p=old.to_dict()['parameters']
            values=parameter_values(settings,p)
            if any(v!=p.get(k) for k,v in values.items()):
                self._editing=(settings.building_id,old.hash,values)
                self._pending=old.edited(lambda d:d['parameters'].update(values))
                self.preset_name=old.to_dict()['metadata']['display_name']
                return context.window_manager.invoke_props_dialog(self,width=440)
        return self.execute(context)

    def draw(self,context):
        self.layout.label(text='설계를 전환하기 전에 적용 전 변경을 보관할 수 있습니다.')
        self.layout.prop(self,'save_before',expand=True)
        if self.save_before=='SAVE': self.layout.prop(self,'preset_name')
        self.layout.label(text='취소하면 현재 편집 상태를 유지합니다.')

    def execute(self,context):
        from building_creator.blender.adapters.execution import load_blueprint
        from building_creator.blender.property_groups.settings import synchronize
        from building_creator.operators.jobs import generation_running
        if generation_running(): return {'CANCELLED'}
        obj=selected(context)
        if not obj: return {'CANCELLED'}
        if hasattr(self,'_pid') and (obj['bc_city_placement_id']!=self._pid or obj['bc_city_design_id']!=self._did):
            self.report({'WARNING'},'선택이 변경되었습니다'); return {'CANCELLED'}
        if getattr(self,'_pending',None) is not None:
            from building_creator.blender.property_groups.settings import parameter_values
            bid,expected,values=self._editing
            current=load_blueprint(bid); settings=context.scene.bc_settings
            if (settings.building_id!=bid or current is None or current.hash!=expected or
                    parameter_values(settings,current.to_dict()['parameters'])!=values):
                self.report({'WARNING'},'편집 상태가 변경되었습니다. 수정 범위를 다시 선택하세요.')
                return {'CANCELLED'}
        if getattr(self,'_pending',None) is not None and self.save_before=='SAVE':
            from building_creator.operators.presets import save_design
            save_design(self._pending,self.preset_name)
        pid=obj['bc_city_placement_id']; did=obj['bc_city_design_id']
        if self.scope=='ONE':
            return bpy.ops.building_creator.city_prepare(mode='FORK',design_id=did,placement_id=pid)
        synchronize(context.scene.bc_settings,load_blueprint(did))
        context.scene.bc_city.editing_placement=pid; context.scene.bc_city.edit_scope='ALL'
        return {'FINISHED'}


class BC_OT_city_place(bpy.types.Operator):
    bl_idname='building_creator.city_place'
    bl_label='도시 배치 / Place buildings'
    mode: EnumProperty(items=[(k,k,'') for k in ('PLACE','MOVE','ROTATE','DUPLICATE')],default='PLACE')

    @classmethod
    def poll(cls,context):
        return context.area and context.area.type=='VIEW_3D' and not context.scene.get('bc_city_design_id')

    def invoke(self,context,event):
        if _placing: return {'CANCELLED'}
        self._scene=context.scene; self._area=context.area
        self._region=next(r for r in context.area.regions if r.type=='WINDOW')
        self._rv3d=context.area.spaces.active.region_3d
        self._ghost=None; self._alive=True; self._valid=False; self._candidate=None
        self._overlap=[]; self._key=''; self._yaw=0.; self._pid=None; self._item=None
        self._others={}; self._shapes={}; self._failed_keys=set()
        if self.mode!='PLACE':
            obj=selected(context)
            if not obj:
                self.report({'WARNING'},'건물 한 채를 선택하세요'); return {'CANCELLED'}
            self._pid=obj['bc_city_placement_id']
            self._original=deepcopy(load_city(context.scene).data['placements'][self._pid])
            self._yaw=self._original['yaw']; self._key=self._original['design_id']
            self._item=city_catalog.entries(context.scene)[self._key]
        self._timer=context.window_manager.event_timer_add(.1,window=context.window)
        self._handler=bpy.types.SpaceView3D.draw_handler_add(self._draw,(),'WINDOW','POST_VIEW')
        _placing.add(self); context.scene.bc_city.active=True
        context.window_manager.modal_handler_add(self)
        self._refresh(context); self._motion(context,event)
        return {'RUNNING_MODAL'}

    def _remove_ghost(self):
        if self._ghost is not None:
            try: bpy.data.objects.remove(self._ghost,do_unlink=True)
            except ReferenceError: pass
            self._ghost=None

    def _refresh(self,context):
        self._scene.bc_city.active=True
        if self.mode=='PLACE':
            key=self._scene.bc_city.catalog
            if key!=self._key:
                self._remove_ghost(); self._key=key
            self._item=city_catalog.entries(self._scene).get(key)
        city=load_city(self._scene)
        self._others=city.data['placements'] if city and not city.read_only else {}
        self._shapes=shapes(self._scene)
        if self._item and not self._item['ready'] and not self._item['missing']:
            from building_creator.operators.jobs import generation_running
            if not generation_running() and self._key not in self._failed_keys:
                self._failed_keys.add(self._key)
                bpy.ops.building_creator.city_prepare(mode='PRESET',catalog_key=self._key)
        from building_creator.operators.city_jobs import running as preparing
        if self._item and self._item['ready'] and self._ghost is None and not preparing():
            self._ghost=bpy.data.objects.new('BC Placement preview',None)
            self._ghost['bc_city_preview']=True
            self._ghost.instance_type='COLLECTION'; self._ghost.instance_collection=source_collection(self._item['design_id'])
            self._ghost.hide_select=True; self._ghost.hide_render=True
            self._scene.collection.objects.link(self._ghost)
        self._area.header_text_set('도시 배치 · 클릭 확정 · R/Q/E 회전 · Esc 종료 · 중간버튼/휠 탐색')

    def _point(self,context,event):
        from bpy_extras import view3d_utils
        coord=(event.mouse_x-self._region.x,event.mouse_y-self._region.y)
        origin=view3d_utils.region_2d_to_origin_3d(self._region,self._rv3d,coord)
        direction=view3d_utils.region_2d_to_vector_3d(self._region,self._rv3d,coord)
        ground=self._scene.bc_city.ground
        if ground:
            evaluated=ground.evaluated_get(context.evaluated_depsgraph_get())
            inv=evaluated.matrix_world.inverted()
            hit,point,normal,index=evaluated.ray_cast(inv@origin,(inv.to_3x3()@direction).normalized())
            return evaluated.matrix_world@point if hit else None
        if abs(direction.z)<1e-8: return None
        t=(self._scene.bc_city.plane_z-origin.z)/direction.z
        return origin+direction*t if t>=0 else None

    def _motion(self,context,event):
        if self._item is None:
            self._valid=False; return
        point=self._point(context,event)
        if point is None: self._valid=False; return
        settings=self._scene.bc_city
        p=placement(self._item.get('design_id',self._key),point,self._yaw,settings.clearance)
        if self.mode!='PLACE':
            p['clearance']=self._original['clearance']
        if self.mode=='ROTATE':
            p['position']=self._original['position']
            delta=point-Vector(p['position'])
            step=math.radians(settings.rotation_step)
            p['yaw']=round(math.atan2(delta.y,delta.x)/step)*step
        else:
            p=snap(p,self._item['shape'],self._others,self._shapes,settings.grid,
                   settings.align_distance if settings.align else 0,
                   exclude=self._pid if self.mode in ('MOVE','ROTATE') else None)
            if settings.ground:
                # Snapping changes X/Y. Project that final point onto the ground
                # again while preserving an upright building and yaw-only pose.
                ground=settings.ground.evaluated_get(context.evaluated_depsgraph_get())
                top=max((ground.matrix_world@Vector(v)).z for v in ground.bound_box)+1
                origin=Vector((p['position'][0],p['position'][1],top))
                inv=ground.matrix_world.inverted()
                hit,point,_,_=ground.ray_cast(inv@origin,(inv.to_3x3()@Vector((0,0,-1))).normalized())
                if not hit:
                    self._valid=False; return
                p['position'][2]=(ground.matrix_world@point).z
        self._candidate=p
        self._overlap=collisions(p,self._item['shape'],self._others,self._shapes,
                                exclude=self._pid if self.mode in ('MOVE','ROTATE') else None)
        self._valid=self._item['ready'] and not self._item['missing']
        if self._ghost:
            self._ghost.location=p['position']; self._ghost.rotation_euler=(0,0,p['yaw'])
        self._scene.bc_city.message=('준비 중 · 임시 점유 영역' if not self._item['ready'] else
            '참조 누락' if self._item['missing'] else
            f'겹침 {len(self._overlap)}채' if self._overlap else '배치 가능 · 앞면 화살표 확인')
        self._area.tag_redraw()

    def modal(self,context,event):
        if not self._alive: return {'CANCELLED'}
        if context.scene!=self._scene:
            self._finish(context); return {'CANCELLED'}
        if event.type in ('ESC','RIGHTMOUSE') and event.value=='PRESS':
            self._finish(context); return {'FINISHED'}
        if event.type=='TIMER' and getattr(event,'timer',self._timer)==self._timer:
            self._refresh(context); return {'PASS_THROUGH'}
        inside=(self._region.x<=event.mouse_x<self._region.x+self._region.width and
                self._region.y<=event.mouse_y<self._region.y+self._region.height)
        # Overlapping sidebars occupy part of WINDOW's rectangle. Let their
        # controls receive clicks instead of placing a building behind the UI.
        if any(r.type in ('UI','TOOLS') and r.width>1 and
               r.x<=event.mouse_x<r.x+r.width and r.y<=event.mouse_y<r.y+r.height
               for r in self._area.regions):
            inside=False
        if not inside: return {'PASS_THROUGH'}
        if event.type in ('MIDDLEMOUSE','WHEELUPMOUSE','WHEELDOWNMOUSE','NDOF_MOTION') or event.alt:
            return {'PASS_THROUGH'}
        if event.ctrl and event.type in ('Z','Y'):
            self._finish(context); return {'PASS_THROUGH'}
        if event.type in ('R','Q','E') and event.value=='PRESS':
            self._yaw+=math.radians(90 if event.shift else self._scene.bc_city.rotation_step)*(-1 if event.type=='Q' else 1)
            self._motion(context,event); return {'RUNNING_MODAL'}
        if event.type=='MOUSEMOVE':
            self._motion(context,event); return {'PASS_THROUGH'}
        if event.type=='LEFTMOUSE' and event.value=='PRESS':
            self._motion(context,event)
            if not self._valid or (self._overlap and self._scene.bc_city.block_overlap):
                return {'RUNNING_MODAL'}
            self._remove_ghost()
            p=self._candidate
            action='MOVE' if self.mode in ('MOVE','ROTATE') else 'PLACE'
            self._scene.bc_city.active=False
            result=bpy.ops.building_creator.city_change(action=action,placement_id=self._pid or '',
                design_id=p['design_id'],position=p['position'],yaw=p['yaw'],clearance=p['clearance'])
            if result=={'FINISHED'}:
                # Nested operators in a modal session do not create undo steps.
                # The transient preview is absent from every saved undo state.
                bpy.ops.ed.undo_push(message='City '+action.lower())
            self._scene.bc_city.active=True
            if self.mode!='PLACE' and result=={'FINISHED'}:
                self._finish(context); return {'FINISHED'}
            self._refresh(context); return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}

    def _draw(self):
        if not self._alive or self._candidate is None or bpy.context.area!=self._area: return
        import gpu
        from gpu_extras.batch import batch_for_shader
        p=self._candidate; shape=self._item['shape']
        points=[Vector(v)+Vector((0,0,.06)) for v in corners(p,shape)]
        lines=[]
        for a,b in zip(points,points[1:]+points[:1]): lines.extend((a,b))
        angle=p['yaw']+shape.get('angle',0)+shape['front']
        start=Vector(p['position'])+Vector((0,0,.12))
        direction=Vector((math.cos(angle),math.sin(angle),0))
        end=start+direction*max(2,min(shape['width'],shape['depth'])*.7)
        side=Vector((-direction.y,direction.x,0))
        lines.extend((start,end,end,end-direction+side*.5,end,end-direction-side*.5))
        if not self._item['ready']:
            for a in points: lines.extend((a,a+Vector((0,0,shape['height']))))
        color=(1,.18,.1,1) if self._overlap or self._item['missing'] else (1,.7,.1,1) if not self._valid else (.15,1,.4,1)
        shader=gpu.shader.from_builtin('UNIFORM_COLOR')
        shader.bind(); shader.uniform_float('color',color)
        batch_for_shader(shader,'LINES',{'pos':lines}).draw(shader)

    def _finish(self,context):
        if not self._alive: return
        self._alive=False; _placing.discard(self); self._remove_ghost()
        if self._item and not self._item['ready']:
            from building_creator.operators.city_jobs import _active
            for job in tuple(_active):
                if job.mode=='PRESET' and job.catalog_key==self._key:
                    job._task.request_cancel()
        context.window_manager.event_timer_remove(self._timer)
        bpy.types.SpaceView3D.draw_handler_remove(self._handler,'WINDOW')
        self._area.header_text_set(None); self._area.tag_redraw()
        self._scene.bc_city.active=False

    def cancel(self,context):
        self._finish(context)


def cancel_all():
    for operator in tuple(_placing): operator.cancel(bpy.context)


class BC_OT_city_shortcut(bpy.types.Operator):
    """Fall through to Blender unless a city instance is the active object."""
    bl_idname='building_creator.city_shortcut'
    bl_label='도시 건물 조작'
    action: StringProperty()

    @classmethod
    def poll(cls,context):
        return selected(context) is not None and not _placing

    def execute(self,context):
        if self.action=='DELETE':
            result=bpy.ops.building_creator.city_change(action='DELETE')
            if result=={'FINISHED'}: bpy.ops.ed.undo_push(message='City delete')
            return result
        return bpy.ops.building_creator.city_place('INVOKE_DEFAULT',mode=self.action)


def register_keymaps():
    if bpy.app.background or _keymaps: return
    config=bpy.context.window_manager.keyconfigs.addon
    if config:
        # Object Mode is dispatched ahead of the generic 3D View map.
        km=config.keymaps.new(name='Object Mode',space_type='EMPTY')
        for key,action,shift in (('G','MOVE',False),('R','ROTATE',False),('D','DUPLICATE',True),
                                  ('X','DELETE',False),('DEL','DELETE',False)):
            item=km.keymap_items.new('building_creator.city_shortcut',key,'PRESS',shift=shift,head=True)
            item.properties.action=action; _keymaps.append((km,item))
    else:
        if not bpy.app.timers.is_registered(register_keymaps):
            bpy.app.timers.register(register_keymaps,first_interval=.1)
        return .1


def unregister_keymaps():
    if bpy.app.timers.is_registered(register_keymaps):
        bpy.app.timers.unregister(register_keymaps)
    for km,item in _keymaps: km.keymap_items.remove(item)
    _keymaps.clear()


CLASSES=(BC_OT_city_change,BC_OT_city_action,BC_OT_city_edit,BC_OT_city_place,BC_OT_city_shortcut)
