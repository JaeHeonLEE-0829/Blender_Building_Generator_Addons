from bpy.props import EnumProperty,StringProperty,FloatProperty,BoolProperty
_strings={}
def options(s,kind):
    from building_creator.blender.display_environment import load_environment
    from building_creator.core.roads import identities
    e=load_environment(s.id_data);items=[('NONE','신규 연결' if kind=='junction' else '명시적으로 선택','')]
    if e:
        if kind=='junction':items.extend((k,v['kind']+' · '+k[-8:],k) for k,v in e.data.get('road_junctions',{}).items())
        elif kind=='region':items.extend((k,v.get('name','구역')+' · '+k[-8:],k) for k,v in e.data['regions'].items())
        elif kind=='road':items.extend((k,v.get('name','도로')+' · '+k[-8:],k) for k,v in e.data['roads'].items())
        else:
            r=e.data['roads'].get(s.junction_road_a_id if kind=='segment_a' else s.junction_road_b_id)
            if r:
                ids=identities(r,s.junction_road_a_id if kind=='segment_a' else s.junction_road_b_id)[0 if kind=='point_b' else 1]
                items.extend((k,str(i+1)+' · '+k[-8:],k) for i,k in enumerate(ids))
    return [_strings.setdefault(x,x) for x in items]
def selector(kind,field,name):
    return EnumProperty(name=name,items=lambda s,c:options(s,kind),get=lambda s:next((i for i,x in enumerate(options(s,kind)) if x[0]==(getattr(s,field) or 'NONE')),0),set=lambda s,i:setattr(s,field,'' if i==0 else options(s,kind)[i][0]))
PROPERTIES={
 'junction_id':StringProperty(), 'junction_selection':selector('junction','junction_id','교차로'),
 'junction_region_id':StringProperty(),'junction_region':selector('region','junction_region_id','소유 구역'),
 'junction_road_a_id':StringProperty(),'junction_road_a':selector('road','junction_road_a_id','관통 도로 A'),
 'junction_road_b_id':StringProperty(),'junction_road_b':selector('road','junction_road_b_id','연결 도로 B'),
 'junction_segment_a_id':StringProperty(),'junction_segment_a':selector('segment_a','junction_segment_a_id','A 연결 구간'),
 'junction_segment_b_id':StringProperty(),'junction_segment_b':selector('segment_b','junction_segment_b_id','B 연결 구간'),
 'junction_point_b_id':StringProperty(),'junction_point_b':selector('point_b','junction_point_b_id','T자 B 끝점'),
 'junction_kind':EnumProperty(name='연결 종류',items=[('T','T자','B의 끝점을 A 구간에 연결'),('CROSS','십자','A와 B 구간 내부의 직교 교차')]),
 'junction_height':FloatProperty(name='접합 월드 높이(m)',default=.06),
 'junction_width_a':FloatProperty(name='A 도로 폭(m)',default=4,min=.5,max=30),
 'junction_walk_a':FloatProperty(name='A 한쪽 보도(m)',default=1,min=0,max=5),
 'junction_width_b':FloatProperty(name='B 도로 폭(m)',default=4,min=.5,max=30),
 'junction_walk_b':FloatProperty(name='B 한쪽 보도(m)',default=1,min=0,max=5),
 'junction_coedit_crossings':BoolProperty(name='영향 횡단보도 함께 편집',description='같은 도로망에서 참조가 바뀌는 모든 횡단보도 ID를 미리보기하고 기존 치수·연결 대상을 유지해 함께 갱신합니다',default=False),
}
