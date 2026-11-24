import bpy,math
from building_creator.blender.display_environment import load_environment, display_panel

def wrap(box,text,width):
    line='';count=0;limit=max(16,int((width-65)/7))
    for c in text:
        n=2 if ord(c)>127 else 1
        if count+n>limit:box.label(text=line);line='';count=0
        line+=c;count+=n
    if line:box.label(text=line)

@display_panel
class BC_PT_parcel_layout(bpy.types.Panel):
    bl_label='필지 · 선택 프리셋 자동배치';bl_idname='BC_PT_parcel_layout';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator'
    @classmethod
    def poll(cls,context):return context.region and context.region.type=='UI' and load_environment(context.scene) is not None
    def draw(self,context):
        from building_creator.operators.parcel_layout import _drafts
        s=context.scene.bc_environment;col=self.layout.column();col.enabled=not s.busy
        row=col.row(align=True)
        for action,label in (('SYNC','대상 목록 갱신'),('ALL','전체 선택'),('NONE','선택 해제')):row.operator('building_creator.parcel_layout_selection',text=label).action=action
        for t in s.layout_targets:col.prop(t,'selected',text=t.label)
        col.operator('building_creator.preset_browser',text='이미지 브라우저 · 프리셋 목록 선택',icon='ASSET_MANAGER').mode='LAYOUT'
        for i,p in enumerate(s.layout_presets):
            box=col.box();wrap(box,p.label,context.region.width);row=box.row(align=True);row.prop(p,'weight');op=row.operator('building_creator.parcel_layout_selection',text='',icon='X');op.action='REMOVE_PRESET';op.index=i
        col.prop(s,'layout_seed');col.prop(s,'layout_height');col.prop(s,'layout_margin')
        wrap(col,'필지당 한 채 · 선택 프리셋이 맞지 않으면 전체 차단 · 축소/대체 없음',context.region.width)
        col.operator('building_creator.parcel_layout',text='자동배치 미리보기').action='PREVIEW'
        p=_drafts.get(context.scene.as_pointer())
        if p:
            box=col.box();wrap(box,'주황: 유효 · 빨강: 부적합 · 기존 장면은 확정 전 유지',context.region.width)
            box.prop(s,'layout_details')
            for r in p['report']:
                wrap(box,r['name']+' → '+r['preset_name'],context.region.width)
                if s.layout_details:
                    wrap(box,'신규 배치 '+r['placement_id'][-8:]+' / 대지 '+r['site_id'][-8:]+' / 설계 '+str(r['design_id'])[-8:],context.region.width)
                    if r['position'] is not None:wrap(box,'로컬 '+str([round(v,3) for v in r['position']])+' · '+str(round(math.degrees(r['yaw']),2))+'°',context.region.width)
                for reason in r['reasons']:wrap(box,'차단: '+reason,context.region.width)
            row=box.row(align=True);apply=row.row();apply.enabled=not p['blocked'];apply.operator('building_creator.parcel_layout',text='자동배치 확정',icon='CHECKMARK').action='APPLY';row.operator('building_creator.parcel_layout',text='취소',icon='X').action='CANCEL'
        if s.message:wrap(self.layout,s.message,context.region.width)
