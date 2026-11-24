import bpy
from building_creator.blender.display_environment import load_environment, display_panel
from building_creator.ui.panels.parcel_layout import wrap
@display_panel
class BC_PT_utility_connections(bpy.types.Panel):
    bl_label='전신주 · 전력/통신 연결';bl_idname='BC_PT_utility_connections';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator';bl_order=-13
    @classmethod
    def poll(cls,c):return c.region and c.region.type=='UI' and load_environment(c.scene) is not None
    def draw(self,c):
        from building_creator.operators.utility_connections import _drafts
        s=c.scene.bc_environment;col=self.layout.column();col.enabled=not s.busy and not load_environment(c.scene).read_only
        wrap(col,'전신주는 생활시설에서 한국/일본 자산을 명시적으로 배치 · 건축 양식과 독립',c.region.width)
        col.prop(s,'utility_action')
        if s.utility_action=='RESTORE':col.prop(s,'utility_retired')
        elif s.utility_action!='CREATE':col.prop(s,'utility_selection');col.operator('building_creator.utility_connection_edit',text='선택한 전선 값 읽기').action='LOAD'
        if s.utility_action in ('CREATE','RECONNECT'):col.prop(s,'utility_source');col.prop(s,'utility_target');col.prop(s,'utility_cross_village')
        if s.utility_action not in ('REMOVE','RETIRE','RESTORE'):
            for field in ('utility_sag','utility_ground_clearance','utility_road_clearance'):col.prop(s,field)
        wrap(col,'마을 내 연결 또는 명시적 두 마을 연결 · 같은 실제 지면과 국가 프로필 · 수평 거리3–60m · 가로대 수직축 ±30° · 전력3상+통신 각32분할 · 지면4.5m/도로5.5m 이상.',c.region.width)
        col.operator('building_creator.utility_connection_edit',text='전선 연결 미리보기').action='PREVIEW';draft=_drafts.get(c.scene.as_pointer())
        if draft:
            q=draft['proposal'];r=q['report'];row=col.row();apply=row.row();apply.enabled=not q['blocked'];apply.operator('building_creator.utility_connection_edit',text='전선 확정').action='APPLY';row.operator('building_creator.utility_connection_edit',text='전선 취소').action='CANCEL'
            box=col.box();wrap(box,'차단' if q['blocked'] else '확정 가능',c.region.width);wrap(box,'장면 소유 · '+r['span_id'],c.region.width)
            for label,v in (('이전',r['before']),('변경',r['after'])):
                if v:wrap(box,label+' · '+v['source_facility_id']+' → '+v['target_facility_id']+' · 처짐 '+str(v['sag']),c.region.width)
            for wid in r['wire_ids']:wrap(box,'실제 전선 · '+wid,c.region.width)
            for ref in r['references']:wrap(box,'유지 전신주 '+ref['facility_id']+' · 마을 '+ref['owner_id']+' · 프레임 '+ref['frame_id']+' · 지면 '+ref['ground_id']+' · 구역 '+ref['region_id'],c.region.width)
            for reason in r['reasons']:wrap(box,reason,c.region.width)
            wrap(box,'유지 · '+', '.join(r['fixed']),c.region.width)
        if s.message:wrap(col,s.message,c.region.width)
