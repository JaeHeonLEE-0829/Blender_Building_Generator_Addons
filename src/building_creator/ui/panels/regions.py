import bpy
from building_creator.blender.display_environment import load_environment, display_panel

@display_panel
class BC_PT_regions(bpy.types.Panel):
    bl_label='구역 · 다각형 경계'
    bl_idname='BC_PT_regions'
    bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator'
    @classmethod
    def poll(cls,context):return context.region and context.region.type=='UI' and load_environment(context.scene) is not None
    def draw(self,context):
        from building_creator.core.regions import polygon
        from building_creator.operators.regions import _drafts
        s=context.scene.bc_environment;env=load_environment(context.scene);layout=self.layout
        col=layout.column();col.enabled=not s.busy and not env.read_only
        col.prop(s,'region_operation');r=env.data['regions'].get(s.region)
        if s.region_operation=='CREATE':
            col.prop(s,'region_create_ground');col.prop(s,'region_create_name');col.prop(s,'region_create_shape')
            if s.region_create_shape=='POLYGON':col.prop(s,'region_create_polygon')
            else:
                col.prop(s,'region_create_center');row=col.row(align=True);row.prop(s,'region_create_width');row.prop(s,'region_create_depth');col.prop(s,'region_create_yaw')
            col.label(text='기존 지면·소유자·좌표계 유지 · 빈 영역에 신규 생성')
        else:col.prop(s,'region')
        if r and s.region_operation!='CREATE':
            name=env.data.get('villages',{}).get(r.get('owner_id'),{}).get('name','장면')
            col.label(text=name+' · 경계 점 '+str(len(polygon(r)))+'개')
            col.prop(s,'region_index')
            if s.region_operation in ('ADD','MOVE'):col.prop(s,'region_position')
            if s.region_operation=='SNAP':col.prop(s,'region_neighbor');col.prop(s,'region_tolerance')
            if s.region_operation=='UNLINK':
                col.prop(s,'region_junction')
                col.label(text='선택한 관계 하나에서만 점 분리 · 좌표 유지')
            col.prop(s,'region_neighbors')
        if r or s.region_operation=='CREATE':
            col.label(text='대지·도로·지형·건물·식생은 이동하지 않습니다.')
            col.operator('building_creator.region_boundary',text='경계 변경 미리보기').action='PREVIEW'
        draft=_drafts.get(context.scene.as_pointer())
        if draft:
            box=col.box();box.label(text='주황 경계 · 함께 바뀌는 구역 전체')
            for item in draft['proposal']['report']:
                region=draft['proposal']['environment'].data['regions'][item['region_id']];owner=env.data.get('villages',{}).get(item['owner_id'],{}).get('name','장면')
                box.label(text=region.get('name',item['region_id'][-8:])+' · '+owner)
                from building_creator.ui.panels.parcel_layout import wrap
                wrap(box,'대상 구역 · '+item['region_id']+' · 지면 '+region['ground_id'],context.region.width)
                box.label(text='로컬 XY: '+str(len(item['before']))+'점 → '+str(len(item['after']))+'점')
                if not item['changes']:box.label(text='공유 관계·형식 변경 · 좌표 유지')
                if item.get('relations_before')!=item.get('relations_after'):
                    for key,label in [('relations_before','이전 공유 관계'),('relations_after','새 공유 관계')]:wrap(box,label+' · '+str(item.get(key,{})),context.region.width)
                for change in item['changes']:
                    show=lambda p:'없음' if p is None else str(tuple(round(v,3) for v in p))
                    box.label(text=change['point_id'][-6:]+' · 월드 XY')
                    box.label(text=show(change['before'])+' → '+show(change['after']))
            row=box.row(align=True)
            row.operator('building_creator.region_boundary',text='경계 확정',icon='CHECKMARK').action='APPLY'
            row.operator('building_creator.region_boundary',text='경계 취소',icon='X').action='CANCEL'
        if s.message:
            from building_creator.ui.panels.parcel_layout import wrap
            wrap(layout,s.message,context.region.width)
