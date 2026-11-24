"""Small native footprint selector; cached PNG icons, no generation on drag."""
from pathlib import Path
import bpy
from bpy.props import EnumProperty

_previews=None
_items=[]
FACE_ITEMS=[
    ('front','전면 · front',''),('right','오른쪽 외벽 · right',''),
    ('back','후면 · back',''),('left','왼쪽 외벽 · left',''),
    ('inner_back','안쪽 가로벽 · inner_back',''),
    ('inner_left','왼쪽 날개 안벽 · inner_left',''),
    ('inner_right','오른쪽 날개 안벽 · inner_right',''),
    ('back_left','왼쪽 날개 끝 · back_left',''),
    ('back_right','오른쪽 날개 끝 · back_right',''),
    ('shoulder_right','T 오른쪽 어깨 · shoulder_right',''),
    ('stem_right','T 줄기 오른쪽 · stem_right',''),
    ('stem_left','T 줄기 왼쪽 · stem_left',''),
    ('shoulder_left','T 왼쪽 어깨 · shoulder_left',''),
    *[(f'edge_{i}',f'기존 다각형 면 {i} · edge_{i}','') for i in range(1,32)],
]


def footprint_items(self,context):
    global _previews
    if _previews is None:
        import bpy.utils.previews
        _previews=bpy.utils.previews.new()
        for i,(key,label) in enumerate((('RECTANGLE','직사각형'),('L','L · 한 날개'),
                                       ('U','U · 열린 안뜰'),('T','T · 호환 평면'))):
            icon=_previews.load(key,str(Path(__file__).parents[1]/'resources'/'footprints'/(key+'.png')),'IMAGE')
            _items.append((key,label,'앞면은 그림 아래쪽입니다 / Front is at bottom',icon.icon_id,i))
    return _items


class BC_OT_kit_face(bpy.types.Operator):
    bl_idname='building_creator.kit_face'
    bl_label='선택 부품의 면을 출입구로 / Use selected face'
    bl_description='선택 벽 또는 창의 안정적인 면 ID를 출입구 설정에 사용합니다. 변경 적용으로 확정하세요'
    action: EnumProperty(items=[('ENTRANCE','Set entrance',''),('SELECT','Select entrance wall','')])

    def execute(self,context):
        from building_creator.operators.building import authoring_scene,selected_id
        from building_creator.blender.adapters.execution import load_blueprint
        from building_creator.operators.jobs import generation_running
        if generation_running(): return {'CANCELLED'}
        bid=selected_id(context); bp=load_blueprint(bid)
        if not bp: return {'CANCELLED'}
        settings=authoring_scene(context,bid).bc_settings
        components=bp.to_dict()['components']
        if self.action=='ENTRANCE':
            obj=context.active_object
            c=components.get(obj.get('bc_component_id')) if obj else None
            eid=c['parameters'].get('edge_id') if c else None
            if not eid or eid.startswith('stairhead.'):
                self.report({'WARNING'},'벽 또는 창 부품을 선택하세요 / Select a wall or window')
                return {'CANCELLED'}
            settings.entrance_facade=eid
        else:
            cid=next((cid for cid,c in components.items() if c['component_type']=='FACADE' and
                      c['parameters'].get('edge_id')==settings.entrance_facade and c['parameters'].get('floor')==1),None)
            obj=next((o for o in context.scene.objects if o.get('bc_component_id')==cid),None)
            if obj is None: return {'CANCELLED'}
            for other in context.selected_objects: other.select_set(False)
            obj.select_set(True); context.view_layer.objects.active=obj
        return {'FINISHED'}


class BC_OT_kit_window(bpy.types.Operator):
    bl_idname='building_creator.kit_window'
    bl_label='선택 창호 모듈 교체 / Replace selected window'
    bl_description='창의 위치와 개구부 크기를 유지하고 이 부품에만 명시적 오버라이드를 저장합니다'
    module: EnumProperty(items=[('SLIDING','미닫이 / Sliding',''),
                                ('LATTICE','격자 / Lattice',''),
                                ('DEEP','깊은 프레임 / Deep frame','')])

    def invoke(self,context,event):
        return context.window_manager.invoke_props_dialog(self)

    def draw(self,context):
        self.layout.prop(self,'module')
        self.layout.label(text='기존 위치·크기 유지 · 모듈 지원 범위 검사')

    def execute(self,context):
        from building_creator.operators.building import authoring_scene,selected_id
        from building_creator.blender.adapters.execution import load_blueprint
        from building_creator.blender.property_groups.settings import parameter_values
        from building_creator.operators.jobs import generation_running
        from building_creator.profiles.architecture import replace_window
        if generation_running(): return {'CANCELLED'}
        try:
            bid=selected_id(context);bp=load_blueprint(bid)
            if not bp: raise ValueError('Select a kit window.')
            settings=authoring_scene(context,bid).bc_settings
            p=bp.to_dict()['parameters']
            if any(p.get(k)!=v for k,v in parameter_values(settings,p).items()):
                raise ValueError('Apply or cancel pending building settings before replacing one window.')
            obj=context.active_object
            cid=obj.get('bc_component_id','') if obj else ''
            replace_window(bp,cid,self.module)
            return bpy.ops.building_creator.generate(new_building=False,expected_hash=bp.hash,
                target_building=bid,kit_component=cid,kit_module=self.module)
        except (ValueError,KeyError,TypeError) as exc:
            self.report({'ERROR'},str(exc));return {'CANCELLED'}


def draw_kit(layout,settings,tab,ko):
    """Return True when this tab was handled by the supported kit controls."""
    from building_creator.profiles.architecture import STYLES
    key=settings.architectural_style
    if tab=='BUILDING':
        box=layout.box()
        box.label(text='평면 · 아래쪽이 전면' if ko else 'Footprint · front at bottom')
        box.template_icon_view(settings,'archetype',show_labels=True,scale=4,scale_popup=4)
        box.prop(settings,'archetype',text='')
        if key=='LEGACY': return False
        box.prop(settings,'kit_detail')
        for field in ('width','depth','floors','floor_height','kit_ground_height','site_orientation'):
            box.prop(settings,field)
        if settings.archetype in ('L','U'):
            box.label(text='안쪽 공간 = 전체 크기 − 날개·가로동 폭')
            box.prop(settings,'wing_width'); box.prop(settings,'bar_depth')
            box.prop(settings,'wing_drop')
        box.prop(settings,'setback_floors')
        if settings.setback_floors: box.prop(settings,'upper_setback')
        box.label(text='닫힌 중정·곡선 평면은 미지원 / No closed courts or curves',icon='INFO')
        return True
    if key=='LEGACY': return False
    if tab=='OPENINGS':
        box=layout.box()
        if settings.kit_version>=2:
            box.prop(settings,'kit_ground_use')
            for field in ('kit_facade_detail','kit_services','kit_variation'):
                box.prop(settings,field)
        for field in ('kit_bay_width','kit_window_module','window_width','window_height','frame',
                      'entrance_facade','entrance_bay','door_width','door_height'):
            box.prop(settings,field)
        row=box.row()
        row.operator('building_creator.kit_face',text='선택한 면 → 출입구').action='ENTRANCE'
        row.operator('building_creator.kit_face',text='출입구 면 표시').action='SELECT'
        box.operator('building_creator.kit_window')
        if STYLES[key]['balcony']!='NONE': box.prop(settings,'balcony')
        box.label(text='부품 이동·교체는 아래 전문가 도구의 명시적 수정으로 저장',icon='INFO')
        return True
    if tab=='ROOF':
        box=layout.box()
        if settings.kit_version>=2 and settings.profile=='HOUSE' and key=='TOKYO_SHOWA':
            box.prop(settings,'kit_roof_pitch');box.prop(settings,'kit_eave')
            box.label(text='평면을 따라 자른 단일 용마루 · L/U 안쪽 공간 유지')
            return True
        box.prop(settings,'roof_parapet'); box.prop(settings,'kit_rooftop')
        box.label(text='상층 후퇴·낮은 날개의 옥상과 난간은 자동 연결')
        box.label(text='교차 경사지붕·기존 외피 매스는 이 키트에서 미지원',icon='INFO')
        return True
    if tab=='LANDSCAPE':
        return False
    return False


def clear_icons():
    global _previews
    if _previews:
        import bpy.utils.previews
        bpy.utils.previews.remove(_previews)
    _previews=None; _items.clear()
