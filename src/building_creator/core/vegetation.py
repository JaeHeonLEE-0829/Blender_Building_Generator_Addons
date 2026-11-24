"""Authored scatter identity/protection and brush constraints. No Blender access."""
from copy import deepcopy
import math
from building_creator.core.values import digest,seed_for
from building_creator.core.environment import contains,polygon_distance,segment_distance

KEY='org.buildingcreator.vegetation_edit'
VERSION='1.0.0'
MESH_VERSION='1.1.0'
FAMILY_VERSION='1.2.0'
DENSE_VERSION='1.3.0'
KINDS=('TREE','SHRUB','GRASS','ROCK')

def metadata(settings):return settings.get('extensions',{}).get(KEY,{})

def validate(settings):
    edit=metadata(settings)
    if not edit:
        if settings.get('resource_version') in (5,6):raise ValueError('새 식생 자원에는 명시적인 형태 편집 버전이 필요합니다.')
        return
    if edit.get('version') not in (VERSION,MESH_VERSION,FAMILY_VERSION,DENSE_VERSION):raise ValueError('지원하지 않는 식생 편집 기록입니다.')
    from building_creator.core.vegetation_catalog import variants
    version=settings.get('resource_version',1)
    if (version==5)!=(edit.get('version')==FAMILY_VERSION) or (version==6)!=(edit.get('version')==DENSE_VERSION):raise ValueError('식생 형태 기록과 자원 버전이 일치하지 않습니다.')
    if version in (5,6) and settings.get('resource_base') not in (2,3,4):raise ValueError('식생 원래 자원 버전이 누락됐습니다.')
    known=set()
    for kind,rows in settings.get('frozen_points',{}).items():
        if kind not in KINDS:raise ValueError('지원하지 않는 식생 종류입니다.')
        for p in rows:
            if len(p)<7 or any(type(v) not in (int,float) or not math.isfinite(v) for v in p[:5]) or p[3]<=0 or type(p[5]) is not int or not 0<=p[5]<variants(kind,version if version>=2 else 2) or not isinstance(p[6],str) or not p[6] or p[6] in known:raise ValueError('식생 위치·변형·ID가 잘못됐거나 중복됐습니다.')
            known.add(p[6])
    if not isinstance(edit.get('entities',{}),dict) or not isinstance(edit.get('removed',{}),dict):raise ValueError('식생 보호/제외 기록이 잘못됐습니다.')
    for x in edit.get('exclusion_discs',[]):
        if len(x['center'])!=2 or not all(math.isfinite(v) for v in [*x['center'],x['radius']]) or x['radius']<=0:raise ValueError('잘못된 식생 제외 영역입니다.')

def rows(settings):return [(kind,p) for kind,values in settings.get('frozen_points',{}).items() for p in values]

def selection_snapshot(gid,kind,row,frame,display):
    """UI round-trip receipt, not another source of point coordinates."""
    return {'version':1,'entity_id':row[6],'ground_id':gid,'point_signature':digest([gid,kind,row,frame]),'display':deepcopy(display)}

def edit_display_input(snapshot,gid,kind,row,frame,display,options):
    """Recover authority doubles only for exactly unchanged displayed fields.

    Native UI floats may round a stored double. No numerical tolerance is
    involved: even a one-float32-step user change must remain a real edit.
    """
    if snapshot.get('version')!=1 or snapshot.get('entity_id')!=row[6] or snapshot.get('ground_id')!=gid or snapshot.get('point_signature')!=digest([gid,kind,row,frame]):raise ValueError('선택한 식생의 원본·좌표계가 바뀌었습니다. 가까운 항목 선택으로 다시 확인하세요: '+row[6])
    previous=snapshot.get('display',{})
    if set(previous)!=set(display) or set(display)!={'position','scale','yaw'}:raise ValueError('식생 표시값 기록을 다시 선택하여 확인하세요.')
    result=deepcopy(options)
    for field,index in (('scale',3),('yaw',4)):
        if display[field]==previous[field]:result[field]=row[index]
    position=None if display['position']==previous['position'] else list(display['position'])
    return result,position

def protected(meta):return bool(meta.get('locked') or meta.get('manual') or meta.get('user_modified') or meta.get('detached'))

def reframe(settings,transform):
    """Known spatial history follows the same frame as its preserved points."""
    edit=metadata(settings)
    for disc in edit.get('exclusion_discs',[]):disc['center']=transform(disc['center'])[:2]
    for stroke in edit.get('strokes',[]):stroke['centers']=[transform(p)[:2] for p in stroke['centers']]
    for record in edit.get('removed',{}).values():record['point'][:3]=transform(record['point'][:3])

def freeze(settings,groups):
    """Normalize only on explicit editing; preserve every existing visual value."""
    value=deepcopy(settings);points={}
    for kind,values in groups.items():
        points[kind]=[]
        for row in values:
            p=list(deepcopy(row));variant=p[5] if len(p)>5 else seed_for(42,p[0],p[1])%3
            key=p[6] if len(p)>6 else digest([settings.get('seed',0),kind,p[:2]])
            p=[*p[:5],variant,key,*p[7:]];points[kind].append(p)
    value.update(frozen_points=points,layout_version=4,layout_hash=digest(points))
    ext=value.setdefault('extensions',{});ext.setdefault(KEY,{'version':VERSION,'entities':{},'removed':{},'exclusion_discs':[],'strokes':[]})
    validate(value);return value

def config(value):
    v={'kind':'TREE','family':0,'filter_kind':'ALL','radius':4.,'spacing':2.,'density':1.,'scale':1.,'scale_jitter':.2,'yaw':0.,'yaw_jitter':math.pi,'variant':0,'random_variant':True,'keep_variation':True,'seed':42,'slope_max':90.,'height_min':-10000.,'height_max':10000.,'water_distance':0.,**value}
    for name,lo,hi in [('radius',.1,100),('spacing',.25,50),('density',0,1),('scale',.05,5),('scale_jitter',0,.9),('yaw',-1e6,1e6),('yaw_jitter',0,math.tau),('slope_max',0,90),('height_min',-10000,10000),('height_max',-10000,10000),('water_distance',0,1000)]:
        x=v[name]
        if type(x) not in (int,float) or not math.isfinite(x) or not lo<=x<=hi:raise ValueError('식생 브러시 설정 범위 밖: '+name)
    if v['kind'] not in KINDS or v['filter_kind'] not in ('ALL',*KINDS) or type(v['seed']) is not int or type(v['variant']) is not int or not 0<=v['variant']<3 or v['height_min']>v['height_max']:raise ValueError('식생 종류·시드·고도 설정을 확인하세요.')
    from building_creator.core.vegetation_catalog import encode
    encode(v['kind'],v['family'],v['variant'])
    return v

def excluded(settings,x,y):
    if any(polygon_distance(x,y,poly)<=0 for poly in settings.get('exclusions',[])):return '기존 제외 다각형'
    if any(math.dist([x,y],d['center'])<=d['radius'] for d in metadata(settings).get('exclusion_discs',[])):return '제거 브러시 제외 기록'
    return None

def plant_radius(kind,scale):return {'TREE':2.5,'SHRUB':1.2,'GRASS':.8,'ROCK':1.}[kind]*scale

def layout_conflicts(document,plan,report):
    """Conservative plant envelope; stable ground-local IDs identify conflicts."""
    from building_creator.core.frames import point
    plants=[]
    for entry in plan.components:
        if entry.geometry_value('kind')!='ENV_SCATTER':continue
        geometry=entry.payload['geometry'];frame=geometry.get('frame',{'origin':[0,0,0],'yaw':0})
        for kind,values in geometry['groups'].items():
            for p in values:plants.append((kind,point(frame,p[:3]),p[3],p[6] if len(p)>6 else digest([kind,p[:2]])))
    for row in report:
        if row['reasons'] or not row.get('site'):continue
        site=row['site'];frame=document.data['frames'][site['frame_id']];poly=[point(frame,p)[:2] for p in site['polygon']];access=[point(frame,p) for p in site.get('access',[])]
        collisions=[]
        for kind,p,scale,key in plants:
            radius=plant_radius(kind,scale)
            if polygon_distance(*p[:2],poly)<radius or any(segment_distance(*p[:2],a,b)[0]<radius+.95 for a,b in zip(access,access[1:])):collisions.append(key)
        if collisions:row['reasons'].append('기존 식생 '+str(len(collisions))+'개가 새 보호 대지·진입로와 충돌합니다. 브러시로 명시적으로 편집하세요. 잠금·수동 수정 식생은 보존합니다: '+', '.join(k[-12:] for k in collisions[:3]))

class PlacementProtection:
    """Gesture-local values projected from the existing physical-ground authority.

    This is not serialized or retained across a scene yield. A logical LINK ID
    cannot hide another owner's road, site, exclusion or existing scatter.
    """
    def __init__(self,d,gid,plan=None):
        from building_creator.core.frames import point,resolve
        from building_creator.core.parcels import root
        from building_creator.core.environment import road_strips
        self.frame=resolve(d['frames'],d['grounds'][gid]['frame_id'])
        physical=root(d,gid);self.areas=[];self.discs=[];self.water=[];self.neighbors=[]
        def same(item):return root(d,item['ground_id'])==physical
        def pose(item,points):
            frame=resolve(d['frames'],item['frame_id'])
            return [point(self.frame,point(frame,p),inverse=True)[:2] for p in points]
        def area(label,item,polygon):self.areas.append((label,pose(item,polygon)))
        for sid,s in sorted(d['sites'].items()):
            if not same(s):continue
            area('보호 대지 · '+sid,s,s['polygon'])
            # Match the actual 2.1m access footprint, including authored bends.
            path=s.get('access',[])
            if len(path)>1:
                from building_creator.core.access import clearance
                try:polys=clearance(s)
                except ValueError:
                    # Existing tight legacy landings are still protected. Do
                    # not rewrite them to make a brush proposal acceptable.
                    x=[p[0] for p in path];y=[p[1] for p in path]
                    polys=[[[min(x)-1.05,min(y)-1.05],[max(x)+1.05,min(y)-1.05],[max(x)+1.05,max(y)+1.05],[min(x)-1.05,max(y)+1.05]]]
                for poly in polys:area('보호 진입로 · '+sid,s,poly)
        for rid,r in sorted(d['roads'].items()):
            if same(r):
                for poly in road_strips(r):area('도로·보도 보호 영역 · '+rid,r,poly)
        from building_creator.core.fences import layout,access
        for fid,f in sorted(d.get('fences',{}).items()):
            if same(f):
                parts=layout(d,f)
                if not f.get('shared'):access(d,f,parts)
                for part in parts:area('담장·대문 여유 · '+fid+' / '+part['part_id'],f,part.get('clearance_polygon',part['footprint']))
        from building_creator.core.facilities import known,areas
        for fid,f in sorted(d.get('facilities',{}).items()):
            if not same(f):continue
            if not known(f):raise ValueError('미지원 시설의 보호 여유를 추측하지 않습니다: '+fid)
            for poly in areas(f):area('시설 사용 여유 · '+fid,f,poly)
        from building_creator.core.yards import patches
        from building_creator.core.cultivation import record as cultivation
        for pid,p in sorted(d.get('parcels',{}).items()):
            if same(p) and cultivation(p) is not None:area('경작 필지 · '+pid,p,p['polygon'])
            if same(p) and p.get('yard'):
                for patch in patches(p['yard']):area('기존 마당 포장 · '+pid+' / '+patch['yard_id'],p,patch['polygon'])
        for other,s in sorted(d.get('vegetation',{}).items()):
            if other==gid or root(d,other)!=physical:continue
            for poly in s.get('exclusions',[]):area('다른 소유 식생 제외 · '+other,s,poly)
            for disc in metadata(s).get('exclusion_discs',[]):self.discs.append(('다른 소유 제거 기록 · '+other,pose(s,[disc['center']])[0],disc['radius']))
        for wid,edge in sorted(d['water_edges'].items()):
            ground=edge.get('ground_id')
            if ground is not None and root(d,ground)!=physical:continue
            item=edge if edge.get('frame_id') else (d['grounds'][ground] if ground else d['grounds'][gid])
            self.water.append((pose(item,edge.get('points',[])),edge.get('width',0)))
        if plan is not None:
            aliases={key for key in d['grounds'] if key!=gid and root(d,key)==physical}
            for entry in plan.components:
                semantic=entry.component['semantic'];g=entry.payload['geometry']
                if g.get('kind')!='ENV_SCATTER' or not any(semantic.startswith('scatter:'+key+':') for key in aliases):continue
                frame=g.get('frame')
                if frame is None:frame=resolve(d['frames'],entry.component['frame_id'])
                for kind,values in g['groups'].items():
                    for row in values:
                        self.neighbors.append((point(self.frame,point(frame,row[:3]),inverse=True)[:2],row[6] if len(row)>6 else digest([semantic,kind,row[:2]])))

    def reason(self,x,y,size):
        for label,poly in self.areas:
            if polygon_distance(x,y,poly)<size:return label
        for label,center,radius in self.discs:
            if math.dist([x,y],center)<=radius:return label
        return None


def placement_reason(d,gid,xy,sample,cfg,*,exclusions=None,protection=None):
    g=d['grounds'][gid];x,y=xy
    if not contains(g['bounds'],x,y):return '지면 범위 밖'
    reason=excluded(exclusions or {},x,y)
    if reason:return reason
    protection=protection or PlacementProtection(d,gid)
    reason=protection.reason(x,y,plant_radius(cfg['kind'],cfg['scale']))
    if reason:return reason
    try:z=sample(x,y)
    except ValueError:return '지면 구멍·범위 밖'
    world_z=z+d['frames'][g['frame_id']]['origin'][2]
    if not cfg['height_min']<=world_z<=cfg['height_max']:return '고도 제외'
    if cfg['slope_max']<90:
        try:
            delta=.1;dx=(sample(x+delta,y)-sample(x-delta,y))/(2*delta);dy=(sample(x,y+delta)-sample(x,y-delta))/(2*delta)
        except ValueError:return '경사 측정 범위 밖'
        if math.degrees(math.atan(math.hypot(dx,dy)))>cfg['slope_max']:return '경사 제외'
    if cfg['water_distance']:
        for points,width in protection.water:
            if any(segment_distance(x,y,a,b)[0]<cfg['water_distance']+width/2 for a,b in zip(points,points[1:])):return '물가 제외'
    return None
