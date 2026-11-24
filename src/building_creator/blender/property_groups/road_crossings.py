from bpy.props import EnumProperty,StringProperty,FloatProperty
_strings={}
def options(s,kind):
    from building_creator.blender.display_environment import load_environment
    e=load_environment(s.id_data);items=[('NONE','명시적으로 선택','')]
    if e:
        if kind=='junction':items.extend((k,v['kind']+' · '+k[-8:],k) for k,v in e.data.get('road_junctions',{}).items())
        else:
            j=e.data.get('road_junctions',{}).get(s.crossing_junction_id,{})
            if kind=='road':items.extend((m['road_id'],e.data['roads'][m['road_id']].get('name','도로')+' · '+m['road_id'][-8:],m['road_id']) for m in j.get('members',[]))
            else:items.extend((k,v.get('infrastructure_rule','')+' · '+k[-8:],k) for k,v in j.get('crossings',{}).items())
    return [_strings.setdefault(x,x) for x in items]
def selector(kind,field,name):
    return EnumProperty(name=name,items=lambda s,c:options(s,kind),get=lambda s:next((i for i,x in enumerate(options(s,kind)) if x[0]==(getattr(s,field) or 'NONE')),0),set=lambda s,i:setattr(s,field,'' if i==0 else options(s,kind)[i][0]))
PROPERTIES={
 'crossing_junction_id':StringProperty(),'crossing_junction':selector('junction','crossing_junction_id','기존 교차로'),
 'crossing_selection_id':StringProperty(),'crossing_selection':selector('crossing','crossing_selection_id','기존 횡단보도'),
 'crossing_road_id':StringProperty(),'crossing_road':selector('road','crossing_road_id','횡단할 기존 도로'),
 'crossing_action':EnumProperty(name='횡단보도 작업',items=[('CREATE','새 연결','기존 교차로 보도 사이 연결'),('EDIT','명시적 편집','선택한 연결만 변경'),('REMOVE','연결 삭제','다른 도로·필지 유지')]),
 'crossing_leg':EnumProperty(name='교차로 접근 방향',items=[('1','도로 + 방향','저장된 구간의 진행 방향'),('-1','도로 − 방향','저장된 구간의 역방향')]),
 'crossing_offset':FloatProperty(name='교차 도로 끝에서 거리(m)',default=3,min=.1,max=5),
 'crossing_band':FloatProperty(name='횡단보도 폭(m)',default=2,min=1.2,max=5),
 'crossing_ramp':FloatProperty(name='접근 경사 길이(m)',default=1.8,min=1.5,max=5),
 'crossing_rule':EnumProperty(name='기반 시설 규칙',items=[('KR','한국','건축 양식과 독립'),('JP','일본','건축 양식과 독립')])}
