"""Pure road command/plan support using the existing authority and checks."""
from building_creator.core.frames import point
from building_creator.core.parcels import root

FIELDS=('road_selection_id','road_region_id','road_action','road_point_id','road_segment_id','road_insertion','road_position','road_edit_width','road_edit_sidewalk','road_end_position','road_connection','road_connect_target_id','road_connect_segment_id','road_connect_height','road_lane_count','road_lane_forward','road_lane_side','road_handle_start','road_handle_end','road_connect_point_id','road_retired_connection_id')
VECTORS={'road_position','road_end_position','road_handle_start','road_handle_end'}
JUNCTION_FIELDS=('junction_id','junction_kind','junction_road_a_id','junction_segment_a_id','junction_road_b_id','junction_segment_b_id','junction_point_b_id','junction_region_id','junction_height','junction_width_a','junction_walk_a','junction_width_b','junction_walk_b','junction_coedit_crossings')


def compute(env,city,values):
    from building_creator.application.commands.roads import propose
    s=values;connection=None
    if s['road_action'] in ('JOIN','UNJOIN','RESTORE'):
        from building_creator.application.commands.road_connections import propose as connect
        if s['road_action']=='RESTORE' and s.get('road_retired_connection_id') in (None,'','NONE'):
            raise ValueError('복구할 보관 연결을 명시적으로 선택하세요.')
        return connect(env,city,s['road_region_id'],s['road_selection_id'],s['road_point_id'],s['road_connect_target_id'],s['road_connect_point_id'],remove=s['road_action']=='UNJOIN',restore_id=s['road_retired_connection_id'] if s['road_action']=='RESTORE' else '')
    if s['road_action']=='CREATE' and s['road_connection']!='NONE':
        connection={'kind':'CROSS' if s['road_connection']=='CROSS' else 'T','endpoint':'START' if s['road_connection']=='T_START' else 'END','road_id':s['road_connect_target_id'],'segment_id':s['road_connect_segment_id'],'height':s['road_connect_height']}
        if connection['kind']=='CROSS' and s.get('road_connect_segment_b_index'):
            connection['segment_b_index']=int(s['road_connect_segment_b_index'])
    via_points=None
    raw_via=s.get('road_via_points','')
    if s['road_action']=='CREATE' and raw_via:
        import json
        parsed=json.loads(raw_via)
        if isinstance(parsed,list) and parsed:
            via_points=[list(p) for p in parsed]
    return propose(env,city,'' if s['road_action']=='CREATE' else s['road_selection_id'],s['road_region_id'],s['road_action'],point_id=s['road_point_id'],segment_id=s['road_segment_id'],position=list(s['road_position']),end_position=list(s['road_end_position']),width=s['road_edit_width'],sidewalk=s['road_edit_sidewalk'],insertion=s['road_insertion'],connection=connection,lane_count=s['road_lane_count'],lane_forward=s['road_lane_forward'],lane_side=s['road_lane_side'],handle_start=list(s['road_handle_start']),handle_end=list(s['road_handle_end']),via_points=via_points)


def compute_junction(env,city,s):
    from building_creator.application.commands.road_junctions import propose
    p=propose(env,city,junction_id=s['junction_id'],kind=s['junction_kind'],road_a=s['junction_road_a_id'],segment_a=s['junction_segment_a_id'],road_b=s['junction_road_b_id'],segment_b=s['junction_segment_b_id'],point_b=s['junction_point_b_id'],region_id=s['junction_region_id'],height=s['junction_height'],width_a=s['junction_width_a'],walk_a=s['junction_walk_a'],width_b=s['junction_width_b'],walk_b=s['junction_walk_b'],coedit_crossings=s['junction_coedit_crossings'])
    r=p['report'];r['road_id']=r['road_ids'][0];r['after']=r['after_roads'][r['road_id']]
    return p


def mesh_values(document,plan,gid):
    target=root(document.data,gid);vertices=[];faces=[]
    for e in plan.components:
        if not(e.component['semantic'].startswith('terrain:'+target+':') or e.component['semantic']=='mesh:'+target):continue
        g=e.payload['geometry'];frame=g.get('frame',{'origin':[0,0,0],'yaw':0});offset=len(vertices);vertices.extend(point(frame,p) for p in g['vertices'])
        triangles=g.get('triangles') or [t for f in g['faces'] for t in ([f] if len(f)==3 else [[f[0],f[i],f[i+1]] for i in range(1,len(f)-1)])]
        faces.extend([[offset+i for i in tri] for tri in triangles])
    if not faces:raise ValueError('편집할 실제 지면 계획이 없습니다. 새 바닥으로 대체하지 않습니다.')
    return vertices,faces


def heights(sample,points):
    return sample.many(points) if hasattr(sample,'many') else [sample(x,y) for x,y in points]


def contacts(document,report,sample):
    from building_creator.core.roads import bands,support
    if report.get('road_ids'):
        from building_creator.core.road_junctions import project
        roads=project(document.data)
        for rid in report['road_ids']:contacts(document,{'after':roads[rid]},sample)
        return
    r=report['after'];frame=document.data['frames'][r['frame_id']];checked=set()
    for quad in bands(r):
        for indices in ((0,1,2),(0,2,3)):
            poly=[point(frame,quad[i]) for i in indices];sample.covered(poly)
            points=[p for p in sample.contact_points(poly) if p not in checked]
            values=heights(sample,points)
            if len(values)!=len(points):raise ValueError('도로 접지 관찰 응답이 누락됐습니다.')
            for (x,y),actual in zip(points,values):
                checked.add((x,y));local=point(frame,[x,y,0],inverse=True);_,z=support(r,*local[:2])
                if abs(actual-(z+frame['origin'][2]-.06))>.011:raise ValueError('도로·보도와 실제 지면의 접합 높이를 보존할 수 없습니다. 지면 해상도·제어점·종단 높이를 명시적으로 확인하세요.')


def protected_contacts(before,after,report,old_sample,new_sample,*,protected_parcels=()):
    from building_creator.core.environment import road_strips
    features=[]
    for sid,s in before.data['sites'].items():
        frame=before.data['frames'][s['frame_id']];features.append((sid,[point(frame,p) for p in s['polygon']]))
    for pid in protected_parcels:
        parcel=before.data['parcels'][pid];frame=before.data['frames'][parcel['frame_id']];features.append((pid,[point(frame,p) for p in parcel['polygon']]))
    for rid,r in before.data['roads'].items():
        if rid in report.get('road_ids',[report['road_id']]):continue
        frame=before.data['frames'][r['frame_id']];features.extend((rid,[point(frame,p) for p in strip]) for strip in road_strips(r))
    target=root(after.data,report['after']['ground_id'])
    for key,poly in features:
        item=before.data['sites'].get(key) or before.data['roads'].get(key) or before.data['parcels'].get(key)
        if root(before.data,item['ground_id'])!=target:continue
        points=[*old_sample.contact_points(poly),*new_sample.contact_points(poly)]
        old_values,new_values=heights(old_sample,points),heights(new_sample,points)
        if len(old_values)!=len(points) or len(new_values)!=len(points):raise ValueError('보호 지면 관찰 응답이 누락됐습니다: '+key)
        for old,new in zip(old_values,new_values):
            if abs(old-new)>.001:raise ValueError('다른 보호 대지·진입로·도로·필지의 실제 높이가 달라집니다: '+key)


class QueriedSurface:
    """Only a copied projection and a plain-value broker enter the worker."""
    def __init__(self,projection,queries,key,ground_id):
        self.projection=projection;self.queries=queries;self.key=key;self.ground_id=ground_id
    def covered(self,polygon):self.queries.check();return self.projection.covered(polygon,self.queries.check)
    def contact_points(self,polygon):self.queries.check();return self.projection.contact_points(polygon)
    def many(self,points):return self.queries.values(self.key,self.ground_id,points)
