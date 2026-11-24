from bpy.props import EnumProperty,StringProperty,FloatProperty,IntProperty,BoolProperty
_strings={}
def options(s,kind):
    from building_creator.blender.display_environment import load_environment
    env=load_environment(s.id_data);items=[('NONE','명시적으로 선택','')]
    if env:
        if kind=='archive_source':
            from building_creator.operators.fences import _archive_sources
            data=_archive_sources.get(s.id_data.as_pointer(),{})
            if data.get('path')==s.fence_archive_path:
                items.extend((k,k,k) for k in data.get('parts',[]))
            return [_strings.setdefault(x,x) for x in items]
        if kind=='archive':
            from building_creator.operators.fences import _archive_candidates
            item=_archive_candidates.get(s.id_data.as_pointer())
            if item and item['part_id']==s.fence_asset_panel_id and item['document']==s.id_data.get('bc_environment_document') and item['path']==s.fence_archive_path:
                for record in item['records']:
                    asset=record['asset'];identifier=asset['asset_id']+'@'+asset['version'];items.append((identifier,identifier,identifier))
            return [_strings.setdefault(x,x) for x in items]
        if kind=='retired':
            from building_creator.core.fence_archive import KEY,known
            parcel=env.data.get('parcels',{}).get(s.fence_parcel_id);v=env.data.get('villages',{}).get(parcel['owner_id'],{}) if parcel else {}
            archive=v.get('extensions',{}).get(KEY)
            if known(archive):
                for fid,fence in sorted(archive['fences'].items()):
                    if fence.get('parcel_id')==s.fence_parcel_id and bool(fence.get('shared'))==s.fence_shared:items.append((fid,'보존 담장 · '+fid[-8:],fid))
            return [_strings.setdefault(x,x) for x in items]
        if kind=='history':
            from building_creator.core.fence_assets import KEY,known
            fence=env.data.get('fences',{}).get(s.fence_shared_id) if s.fence_shared else next((f for f in env.data.get('fences',{}).values() if f.get('parcel_id')==s.fence_parcel_id and not f.get('shared')),None)
            value=(fence or {}).get('extensions',{}).get(KEY)
            if known(value):
                for record in value.get('history',{}).get(s.fence_asset_panel_id,[]):
                    asset=record.get('asset',{});identifier=asset.get('asset_id','')+'@'+asset.get('version','')
                    if asset.get('asset_id') and asset.get('version'):items.append((identifier,asset.get('display_name',{}).get('en','자산')+' · '+identifier,identifier))
            return [_strings.setdefault(x,x) for x in items]
        if kind=='panel':
            from building_creator.core.fences import layout
            fence=env.data.get('fences',{}).get(s.fence_shared_id) if s.fence_shared else next((f for f in env.data.get('fences',{}).values() if f.get('parcel_id')==s.fence_parcel_id and not f.get('shared')),None)
            if fence:
                try:
                    for part in layout(env.data,fence):
                        if part['role'] in ('PANEL','POST','END','CORNER','SWING','SLIDE'):items.append((part['part_id'],{'PANEL':'패널','POST':'기둥','END':'마감','CORNER':'코너','SWING':'여닫이 대문','SLIDE':'미닫이 대문'}[part['role']]+' '+part['part_id'][-8:]+' · '+format(part['length'],'.3f')+'m',part['part_id']))
                except (ValueError,KeyError):pass
            return [_strings.setdefault(x,x) for x in items]
        if kind in ('parcel','shared_parcel'):values=env.data.get('parcels',{})
        elif kind=='shared':values={k:v for k,v in env.data.get('fences',{}).items() if v.get('shared')}
        else:values={k:v for k,v in env.data['sites'].items() if v.get('parcel_id')==s.fence_parcel_id}
        items.extend((k,v.get('name','공유 담장' if kind=='shared' else '필지' if kind in ('parcel','shared_parcel') else '진입 대지')+' · '+k[-8:],k) for k,v in sorted(values.items()))
    return [_strings.setdefault(x,x) for x in items]
def selector(kind,field,name):
    return EnumProperty(name=name,items=lambda s,c:options(s,kind),get=lambda s:next((i for i,x in enumerate(options(s,kind)) if x[0]==(getattr(s,field) or 'NONE')),0),set=lambda s,i:setattr(s,field,'' if i==0 else options(s,kind)[i][0]))
JOINT_LABELS={'SEPARATE':'독립 기둥','INTEGRAL':'기둥 일체형 패널'}
PROPERTIES={
 'fence_shared':BoolProperty(name='공유 경계 공동 편집'),
 'fence_seam_joint':BoolProperty(name='절단 접합 양쪽 공동 편집',default=False,options={'SKIP_SAVE'}),
 'fence_seam_asset_pair':BoolProperty(name='선택 접합 양쪽에 같은 자산 적용',default=False,options={'SKIP_SAVE'}),
 'fence_shared_confirm_ids':StringProperty(default='[]',options={'SKIP_SAVE','HIDDEN'}),
 'fence_shared_id':StringProperty(),'fence_shared_selection':selector('shared','fence_shared_id','기존 공유 담장'),
 'fence_shared_parcel_id':StringProperty(),'fence_shared_parcel':selector('shared_parcel','fence_shared_parcel_id','둘째 필지'),
 'fence_shared_edge':IntProperty(name='둘째 경계 구간(0부터)',default=0,min=0,max=255),
 'fence_shared_inset':FloatProperty(name='공유 이격(+첫째/-둘째 m)',default=0,min=-2,max=2),
 'fence_parcel_id':StringProperty(),'fence_parcel':selector('parcel','fence_parcel_id','기존 필지'),
 'fence_asset_panel_id':StringProperty(),'fence_asset_panel':selector('panel','fence_asset_panel_id','검사할 기존 담장 부품'),
 'fence_archive_path':StringProperty(name='담장 자산 보관 파일',subtype='FILE_PATH',options={'SKIP_SAVE'}),
 'fence_archive_other':BoolProperty(name='다른 담장 부품의 자산 사용',default=False,options={'SKIP_SAVE'}),
 'fence_archive_source_part':StringProperty(options={'SKIP_SAVE'}),'fence_archive_source':selector('archive_source','fence_archive_source_part','보관 원본 부품'),
 'fence_archive_asset_id':StringProperty(options={'SKIP_SAVE'}),'fence_archive_asset':selector('archive','fence_archive_asset_id','복원할 보관 자산'),
 'fence_asset_history_id':StringProperty(),'fence_asset_history':selector('history','fence_asset_history_id','보존된 이전 자산'),
 'fence_site_id':StringProperty(),'fence_site':selector('site','fence_site_id','기존 진입 대지'),
 'fence_retired_id':StringProperty(options={'SKIP_SAVE'}),'fence_retired':selector('retired','fence_retired_id','복원할 보존 담장'),
 'fence_action':EnumProperty(name='작업',items=[('CREATE','신규 생성','기존 담장을 덮어쓰지 않음'),('EDIT','기존 편집','선택 경계 또는 전체'),('REMOVE','기존 제거','부착물·미지 데이터는 차단'),('RESTORE','보존 담장 복원','원래 필지·ID와 자산을 검증하여 복원')]),
 'fence_edge':IntProperty(name='경계 구간(0부터)',default=0,min=0,max=255),
 'fence_scope':EnumProperty(name='변경 구간',items=[('ALL','전체 경계','생성 시 전체 경계 설정'),('EDGE','선택 구간','선택 경계 구간만 변경')]),
 'fence_joint_style':EnumProperty(name='패널 이음',items=[
     ('KEEP','기존 방식 유지','편집할 때 각 구간의 이음 유지 · 신규 담장의 기본값은 독립 기둥'),
     ('SEPARATE',JOINT_LABELS['SEPARATE'],'패널 사이에 독립된 기둥 부품 설치'),
     ('INTEGRAL',JOINT_LABELS['INTEGRAL'],'패널 자체에 중간 기둥을 결합 · 코너와 대문 마감은 독립 부품으로 유지'),
 ],default='KEEP',options={'SKIP_SAVE'}),
 'fence_kit':EnumProperty(name='담장 키트',items=[('CONCRETE','콘크리트','폐쇄 패널·기둥·코너·마감'),('METAL','금속','피켓·레일·기둥·코너·마감'),('WOOD','목재','판재·레일·기둥·코너·마감')]),
 'fence_material':EnumProperty(name='재질',items=[('LIGHT','밝게',''),('DARK','어둡게',''),('RED','적색','')]),
 'fence_mode':EnumProperty(name='경사 구성',items=[('FOLLOW','경사 추종','15% 이하'),('STEP','계단식','부품 높이 차 0.25m 이하')]),
 'fence_height':FloatProperty(name='높이(m)',default=1.2,min=.5,max=2),
 'fence_inset':FloatProperty(name='경계 안쪽 이격(m)',default=.3,min=.15,max=2),
 'fence_omitted':BoolProperty(name='대상 구간 생략'),
 'fence_gate':EnumProperty(name='대문',items=[('NONE','없음/제거','기존 진입로는 막을 수 없음'),('SWING','양여닫이','안쪽 회전·통과 공간 예약'),('SLIDE','미닫이','구간 진행 방향 이동 공간 예약'),('KEEP','기존 대문 유지','다른 경계 편집 시 유지')]),
 'fence_gate_width':FloatProperty(name='통과 폭(m)',default=3,min=2.1,max=4),
 'fence_gate_position':FloatProperty(name='구간 내 위치',default=.5,min=.05,max=.95),
 'fence_opened':BoolProperty(name='대문 열림',default=True),
}
