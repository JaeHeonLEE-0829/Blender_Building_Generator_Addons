"""Inactive district recipes composing the existing Environment/City authorities."""
import math
from building_creator.core.environment import EnvironmentDocument,BRIDGE_VERSION
from building_creator.core.city import CityDocument
from building_creator.core.values import stable_id,seed_for,digest


def _base(kind,size,seed,expression,origin=(0.,0.,0.)):
    if type(size) not in (int,float) or not math.isfinite(size) or not 128<=size<=256:raise ValueError('개발 구역 범위는128–256m입니다.')
    if type(seed) is not int or expression not in ('ANIME','REALISTIC'):raise ValueError('지원 표현과 정수 시드를 명시하세요.')
    if not isinstance(origin,(tuple,list)) or len(origin)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in origin):raise ValueError('초기 구역 프레임은 유한한 XYZ입니다.')
    env=EnvironmentDocument();d=env.to_dict();owner=env.building_id;gid=stable_id('gnd',owner,kind+'/ground');rid=stable_id('region',owner,kind+'/region');fid=stable_id('frame',owner,kind+'/frame');scope={'owner_id':owner,'frame_id':fid};bounds=[-size/2,-size/2,size/2,size/2]
    d.update(version=BRIDGE_VERSION,seed=seed,expression=expression,resource_version=6,villages={},frames={fid:{**scope,'origin':list(origin),'yaw':0}},connections={},parcels={},facilities={})
    d['grounds']={gid:{**scope,'kind':'TERRAIN','bounds':bounds,'origin':[0,0,0.],'slope':[0,0],'amplitude':0.,'cell_size':2.,'tile_cells':8,'surface_version':3,'extensions':{}}}
    d['regions']={rid:{**scope,'kind':kind,'ground_id':gid,'bounds':bounds,'extensions':{}}}
    return d,{**scope,'ground_id':gid,'region_id':rid}


def _road(d,scope,key,points,width,walk,count=1,*,traffic='RIGHT'):
    from building_creator.core.roads import promote
    from building_creator.core.road_lanes import edit
    rid=stable_id('road',d['environment_id'],key);r={**scope,'points':points,'width':width,'sidewalk':walk,'blend':1.5,'traffic':traffic,'extensions':{}};promote(r,rid,scope['region_id']);edit(r,count,1,traffic);d['roads'][rid]=r;return rid


def _facility(d,scope,key,kind,position=None,*,road_id=None,station=0,side='LEFT',yaw=0.,mode='SIDEWALK',inset=None,facing='TOWARD_ROAD',road_sign=None,support_triangles=None):
    from building_creator.assets.living import resolve
    from building_creator.core.facilities import VERSION,mount,default_light
    fid=stable_id('fac',d['environment_id'],key);v={**scope,'facility_schema_version':VERSION,'facility_id':fid,'asset_kind':kind,'asset_binding':resolve(kind)['binding'],'extensions':{}}
    level=0.
    if road_id:
        from building_creator.core.facility_surface import bind,resolve as resolve_surface
        r=d['roads'][road_id];binding=bind(d,d['regions'][scope['region_id']],road_id,r['segment_ids'][0],side=side,station=station,inset=r['sidewalk']/2 if inset is None else inset,facing=facing,mode=mode);v['surface_binding']=binding;position,yaw,_=resolve_surface(d,binding);v['position']=position;v['yaw']=yaw;level=r['points'][0][2]+.15
        if mode=='ROADSIDE':
            if support_triangles is None:raise ValueError('도로변 시설 초안은 기존 생성 계획의 실제 지면 삼각형을 명시해야 합니다.')
            from building_creator.core.environment import latest_version
            d['version']=latest_version(d['version'],'1.48.0')
    else:v.update(position=[*position,0.],yaw=yaw)
    if kind=='STREETLIGHT':v['lighting']=default_light()
    if road_sign is not None:v['road_sign']=dict(road_sign)
    a,b,c,e=d['grounds'][scope['ground_id']]['bounds'];mount(v,[[[a,b,level],[c,b,level],[c,e,level]],[[a,b,level],[c,e,level],[a,e,level]]] if support_triangles is None else support_triangles);d['facilities'][fid]=v


def _signs(d,scope,road_id,infrastructure,*,mode='SIDEWALK',support_triangles=None):
    from building_creator.assets.road_signs import defaults
    r=d['roads'][road_id];length=math.dist(r['points'][0][:2],r['points'][1][:2]);side='RIGHT' if infrastructure=='KR' else 'LEFT'
    stations=(10.,length-10.) if mode=='ROADSIDE' else (length*.22,length*.78)
    for slot,(travel,station,facing) in enumerate((('FORWARD',stations[0],'OPPOSITE'),('REVERSE',stations[1],'ALONG'))):
        selected=side if travel=='FORWARD' else ('LEFT' if side=='RIGHT' else 'RIGHT');sign={**defaults(),'rule':infrastructure,'travel':travel,'speed':30}
        _facility(d,scope,'road/sign/'+road_id+'/'+str(slot),'SIGN_SPEED',road_id=road_id,station=station,side=selected,facing=facing,mode=mode,inset=2.5 if mode=='ROADSIDE' else None,road_sign=sign,support_triangles=support_triangles)


def _scatter(d,scope,density):
    from building_creator.generators.environment import scatter_points,tile_layout
    from building_creator.core.vegetation import PlacementProtection,freeze,KEY,DENSE_VERSION
    from building_creator.core.vegetation_catalog import encode
    gid=scope['ground_id'];ground=d['grounds'][gid];roads=list(d['roads'].values());sites=list(d['sites'].values());settings={'owner_id':scope['owner_id'],'frame_id':scope['frame_id'],'seed':d['seed'],'density':density,'mix':[.30,.25,.30,.15],'exclusions':[p['polygon'] for p in d['parcels'].values()],'resource_version':4,'layout_version':2,'candidate_spacing':2.}
    groups={k:[] for k in ('TREE','SHRUB','GRASS','ROCK')};protection=PlacementProtection(d,gid)
    for _,box in tile_layout(ground):
        for kind,rows in scatter_points(ground,box,settings,sites,roads,d['strokes'],seed_for(d['seed'],'district/layout')).items():
            for row in rows:
                from building_creator.core.vegetation import plant_radius
                if protection.reason(*row[:2],plant_radius(kind,row[3])):continue
                family=seed_for(d['seed'],'district/family',kind,*row[:2])%({'TREE':3,'SHRUB':2,'GRASS':2,'ROCK':4}[kind]);variation=seed_for(d['seed'],'district/variation',kind,*row[:2])%3;groups[kind].append([*row[:5],encode(kind,family,variation)])
    settings.update(resource_version=6,resource_base=4,extensions={KEY:{'version':DENSE_VERSION,'entities':{},'removed':{},'exclusion_discs':[],'strokes':[]}});d['vegetation']={gid:freeze(settings,groups)}


def commercial(*,size=128.,seed=42,expression='ANIME',infrastructure='KR',
               street_width=6.,shop_spacing=None,fixture_spacing=22.):
    if infrastructure not in ('KR','JP'):raise ValueError('한국/일본 기반 시설 규칙을 건축 양식과 독립 선택하세요.')
    d,scope=_base('COMMERCIAL',size,seed,expression)
    if shop_spacing is None:
        shop_spacing=.5*size
    for name,value in (('주도로 차도 폭',street_width),('상가 중심 간격',shop_spacing),('보도 시설 간격',fixture_spacing)):
        if type(value) not in (int,float) or not math.isfinite(value) or value<=0:
            raise ValueError(f'{name}은 0보다 큰 유한한 미터 값이어야 합니다.')
    if not .5<=street_width<=30:
        raise ValueError('평면 교차로 주도로의 차도 폭은 0.5–30m입니다.')
    traffic='LEFT' if infrastructure=='JP' else 'RIGHT'
    a=_road(d,scope,'commercial/main',[[-.44*size,0,.06],[.44*size,0,.06]],street_width,5.,2,traffic=traffic);b=_road(d,scope,'commercial/branch',[[0,-.44*size,.06],[0,.44*size,.06]],5.,5.,2,traffic=traffic)
    from building_creator.application.commands.road_junctions import propose
    city=CityDocument().edited(lambda c:c.update(version='1.2.0'));env=EnvironmentDocument(d);p=propose(env,city,kind='CROSS',road_a=a,segment_a=d['roads'][a]['segment_ids'][0],road_b=b,segment_b=d['roads'][b]['segment_ids'][0],region_id=scope['region_id'],height=.06)
    if p['blocked']:raise ValueError('상업지 교차로 초안: '+'; '.join(p['report']['reasons']))
    env=p['environment'];jid=p['report']['junction_id']
    from building_creator.application.commands.road_crossings import propose as crossing
    for rid in (a,b):
        for leg in (-1,1):
            p=crossing(env,city,jid,'CREATE',road_id=rid,leg=leg,offset=3.2,band_width=2.,ramp_length=1.8,infrastructure_rule=infrastructure)
            if p['blocked']:raise ValueError('상업지 횡단 연결 초안: '+'; '.join(p['report']['reasons']))
            env=p['environment']
    d=env.to_dict()
    from building_creator.core.road_frontage import candidates,bind,KEY,VERSION
    for slot,(ix,iy) in enumerate(((-1,1),(1,1),(-1,-1),(1,-1))):
        width=depth=.22*size;x=ix*shop_spacing/2;side='LEFT' if iy==1 else 'RIGHT';road=d['roads'][a];setback=.25*size-depth/2-road['width']/2-road['sidewalk']
        q=candidates(road,1,1,side,.44*size+x-width/2,1,width,depth,setback,0,0)[0]
        if q['reasons']:raise ValueError('; '.join(q['reasons']))
        front=bind({'version':VERSION,'road_id':a,'segment':1,'slot':1,'side':side,'span':q['span'],'width':width,'depth':depth,'road_setback':setback,'boundary_setback':0.,'entry_angle':0.,'entry':q['entry']},road,0)
        pid=stable_id('parcel',d['environment_id'],'commercial/plot/'+str(slot));d['parcels'][pid]={**scope,'shape':'RECTANGLE','name':'상가 필지' if slot<3 else '광장 필지','polygon':q['polygon'],'point_ids':[stable_id('ppt',pid,i) for i in range(4)],'extensions':{KEY:front}}
    for i,(kind,x,side) in enumerate([('VENDING_DRINK',-20,'LEFT'),('VENDING_CUP',20,'LEFT'),('BENCH',-42,'LEFT'),('BIN',42,'LEFT'),('STREETLIGHT',-40,'RIGHT'),('STREETLIGHT',40,'RIGHT')]):
        _facility(d,scope,'commercial/facility/'+str(i),kind,road_id=a,station=.44*size+x*(fixture_spacing/22.),side=side)
    for rid in (a,b):_signs(d,scope,rid,infrastructure)
    return EnvironmentDocument(d)


def commercial_buildings(environment):
    from building_creator.profiles.architecture import style_parameters
    from building_creator.profiles.authoring import create_blueprint
    from building_creator.core.city import placement,footprint
    from building_creator.application.commands.environment import connect_placement
    env=environment;d=env.data;owner=env.building_id;gid=next(iter(d['grounds']));ground=d['grounds'][gid];size=ground['bounds'][2]-ground['bounds'][0];city=CityDocument().edited(lambda c:c.update(version='1.2.0'));items=[]
    for slot,(ix,iy,style) in enumerate([(-1,1,'SEOUL_LOWRISE'),(1,1,'TOKYO_SHOWA'),(-1,-1,'CIVIC_BRUTALIST')]):
        pid=stable_id('parcel',owner,'commercial/plot/'+str(slot));values=style_parameters(style,'HOUSE');values.update({'architecture.ground_use':'SHOP','architecture.ground_height':3.2,'site.width':16.,'site.depth':12.,'building.floor_count':3,'vegetation.count':0});bp=create_blueprint('HOUSE',parameters=values)
        polygon=d['parcels'][pid]['polygon']
        center_x=(min(q[0] for q in polygon)+max(q[0] for q in polygon))/2
        p=placement(bp.building_id,(center_x,iy*.25*size,0.),yaw=0 if iy==1 else math.pi);p.update(owner_id=owner,frame_id=ground['frame_id'],environment_id=owner)
        def add(c):c['designs'][bp.building_id]={'design_id':bp.building_id,'owner_id':owner,'name':'상가 '+style};c['placements'][p['placement_id']]=p
        city=city.edited(add);env,city=connect_placement(env,city,p['placement_id'],footprint(bp.to_dict()['parameters']),gid,margin=2.,parcel_id=pid);items.append({'blueprint':bp,'name':'상가 '+style,'placement':city.data['placements'][p['placement_id']]})
    d=env.to_dict();pid=stable_id('parcel',owner,'commercial/plot/3');parcel=d['parcels'][pid]
    from building_creator.core.yards import VERSION,token,capture
    poly=parcel['polygon'];z=0.;a,b,c,e=ground['bounds'];surface=capture(poly,[[[a,b,z],[c,b,z],[c,e,z]],[[a,b,z],[c,e,z],[a,e,z]]]);yard_id=stable_id('yard',owner,'commercial/plaza')
    parcel['yard']={'version':VERSION,'yard_id':yard_id,'polygon':poly,'point_ids':[stable_id('ypt',yard_id,i) for i in range(4)],'surface':surface,'surface_hash':digest(surface),'support_token':token(d,pid),'material':'sidewalk','extensions':{}}
    scope={k:parcel[k] for k in ('ground_id','region_id','owner_id','frame_id')};_scatter(d,scope,.012)
    return EnvironmentDocument(d),city,items


def green(*,size=128.,seed=42,expression='ANIME',**settings):
    from building_creator.generators.green import options,populate
    d,scope=_base('GREEN',size,seed,expression)
    cfg=options(size,settings)
    for i,(x,y) in enumerate(((-.36,-.36),(.36,.36))):d['strokes'].append({**{k:scope[k] for k in ('owner_id','frame_id','ground_id')},'stroke_id':stable_id('stroke',d['environment_id'],'green/mound/'+str(i)),'center':[x*size,y*size],'radius':.16*size,'amount':3. if expression=='ANIME' else 2.})
    _road(d,scope,'green/walking-path',[[-.43*size,-.08*size,.06],[-.15*size,-.08*size,.06],[.15*size,.08*size,.06],[.43*size,.08*size,.06]],cfg['path_width'],0.)
    for i,(kind,xy) in enumerate([('BENCH',[-cfg['facility_spacing']/2,1]),('BENCH',[cfg['facility_spacing']/2,-1]),('BIN',[0,cfg['open_radius']*.55]),('STREETLIGHT',[0,-cfg['open_radius']*.55])]):_facility(d,scope,'green/rest/'+str(i),kind,xy)
    populate(d,scope,cfg);return EnvironmentDocument(d)


def industrial(*,size=192.,seed=42,expression='ANIME',infrastructure='KR',origin=(0.,0.,0.),plot_gap=None):
    if size<192:raise ValueError('공장·하역 마당·서비스 도로를 수용할 개발 공단은192m 이상입니다. 건물을 축소하지 않습니다.')
    if infrastructure not in ('KR','JP'):raise ValueError('한국/일본 전력 시설 규칙을 명시하세요.')
    d,scope=_base('INDUSTRIAL',size,seed,expression,origin);rid=_road(d,scope,'industrial/service',[[-.44*size,0,.06],[.44*size,0,.06]],7.,0.,2,traffic='LEFT' if infrastructure=='JP' else 'RIGHT')
    from building_creator.core.road_frontage import candidates,bind,KEY,VERSION
    width=depth=.32*size
    center_distance=.25*size
    if plot_gap is not None:
        max_gap=.88*size-2*width
        if type(plot_gap) not in (int,float) or not math.isfinite(plot_gap) or not 0<plot_gap<=max_gap:
            raise ValueError(f'두 독립 담장 사이 필지 간격은 0m보다 크고 서비스 도로 전면에 맞는 {max_gap:g}m 이하여야 합니다.')
        center_distance=(width+plot_gap)/2
    for slot,sign in enumerate((-1,1)):
        x=sign*center_distance;road=d['roads'][rid];setback=.24*size-depth/2-road['width']/2
        q=candidates(road,1,1,'LEFT',.44*size+x-width/2,1,width,depth,setback,0,0)[0]
        if q['reasons']:raise ValueError('; '.join(q['reasons']))
        front=bind({'version':VERSION,'road_id':rid,'segment':1,'slot':1,'side':'LEFT','span':q['span'],'width':width,'depth':depth,'road_setback':setback,'boundary_setback':0.,'entry_angle':0.,'entry':q['entry']},road,0)
        pid=stable_id('parcel',d['environment_id'],'industrial/plot/'+str(slot));d['parcels'][pid]={**scope,'shape':'RECTANGLE','name':'공장·하역 필지 '+str(slot+1),'polygon':q['polygon'],'point_ids':[stable_id('ppt',pid,i) for i in range(4)],'extensions':{KEY:front}}
    from building_creator.assets.utility_wires import resolve as wire_asset
    span_limit=wire_asset('POWER',3.,.6)['size_range']['max'][0]
    # Preserve the original four positions exactly while they fit. Larger
    # new drafts repeat poles/ports; the fixed wire asset is never stretched.
    intervals=math.ceil(.84*size/span_limit)
    positions=(-.42,-.14,.14,.42) if .28*size<=span_limit else tuple(-.42+.84*i/intervals for i in range(intervals+1))
    pole_ids=[]
    for i,factor in enumerate(positions):
        key='industrial/power/'+str(i);_facility(d,scope,key,'POLE_'+infrastructure,[factor*size,-8],yaw=math.pi/2);pole_ids.append(stable_id('fac',d['environment_id'],key))
    from building_creator.core.utility_connections import create
    d['utility_spans']={}
    for i,(a,b) in enumerate(zip(pole_ids,pole_ids[1:])):
        sid=stable_id('span',d['environment_id'],'industrial/power/'+str(i));d['utility_spans'][sid]=create(d,a,b,span_id=sid)
    from building_creator.generators.environment import EnvironmentGenerator
    plan=EnvironmentGenerator(_development_regions=('INDUSTRIAL',)).generate(EnvironmentDocument(d));surface=[]
    for entry in plan.components:
        if not entry.component['semantic'].startswith('terrain:'+scope['ground_id']+':'):continue
        g=entry.payload['geometry']
        for face in g['faces']:
            for j in range(1,len(face)-1):surface.append([g['vertices'][k] for k in (face[0],face[j],face[j+1])])
    _signs(d,scope,rid,infrastructure,mode='ROADSIDE',support_triangles=surface)
    return EnvironmentDocument(d)


def industrial_buildings(environment,*,factory_offset=0.):
    from building_creator.profiles.authoring import create_blueprint
    from building_creator.core.city import placement,footprint
    from building_creator.application.commands.environment import connect_placement
    if type(factory_offset) not in (int,float) or not math.isfinite(factory_offset) or not 0<=factory_offset<=40:raise ValueError('새 공장 전면 추가 이격은0–40m입니다. 기존 건물은 이동하지 않습니다.')
    env=environment;d=env.data;owner=env.building_id;gid=next(iter(d['grounds']));ground=d['grounds'][gid];size=ground['bounds'][2]-ground['bounds'][0];city=CityDocument().edited(lambda c:c.update(version='1.2.0'));items=[]
    for slot in range(2):
        pid=stable_id('parcel',owner,'industrial/plot/'+str(slot));bp=create_blueprint('FACTORY',parameters={'site.width':36.,'site.depth':24.,'building.floor_count':slot+1,'building.floor_height':6.,'vegetation.count':0,'material.metallic':.2})
        polygon=d['parcels'][pid]['polygon']
        center_x=(min(q[0] for q in polygon)+max(q[0] for q in polygon))/2
        p=placement(bp.building_id,(center_x,.24*size+factory_offset,0.));p.update(owner_id=owner,frame_id=ground['frame_id'],environment_id=owner)
        def add(c):c['designs'][bp.building_id]={'design_id':bp.building_id,'owner_id':owner,'name':'서비스 공장 '+str(slot+1)};c['placements'][p['placement_id']]=p
        city=city.edited(add);env,city=connect_placement(env,city,p['placement_id'],footprint(bp.to_dict()['parameters']),gid,margin=2.,parcel_id=pid);items.append({'blueprint':bp,'name':'서비스 공장 '+str(slot+1),'placement':city.data['placements'][p['placement_id']]})
    # Capture paving and fence supports from this draft's actual planned
    # triangles, including the protected road/site/access cuts. No flat-floor
    # substitute is used when the planned terrain contains a transition.
    from building_creator.generators.environment import EnvironmentGenerator
    plan=EnvironmentGenerator(_development_regions=('INDUSTRIAL',)).generate(env);vertices=[];triangles=[]
    for entry in plan.components:
        if not entry.component['semantic'].startswith('terrain:'+gid+':'):continue
        g=entry.payload['geometry'];offset=len(vertices);vertices.extend(g['vertices'])
        for face in g['faces']:
            for i in range(1,len(face)-1):triangles.append([offset+face[0],offset+face[i],offset+face[i+1]])
    from building_creator.core.ground_projection import GroundProjection
    from building_creator.core.ground_surface import barycentric
    projection=GroundProjection(vertices,triangles)
    def sample(q):
        x,y=projection.local(q[:2]);levels=[]
        for t in projection.query((x,y,x,y)):
            if id(t) not in projection.upward_ids:continue
            w=barycentric(x,y,*t)
            if w is not None:levels.append(sum(v[2]*weight for v,weight in zip(t,w))+projection.origin[2])
        if not levels:raise ValueError('공단 부착물의 지정 지지 삼각형이 비었거나 범위 밖입니다.')
        return max(levels)
    from building_creator.core.yards import VERSION,COLLECTION_VERSION,token,capture
    d=env.to_dict();surface=[[vertices[i] for i in t] for t in triangles]
    for slot in range(2):
        pid=stable_id('parcel',owner,'industrial/plot/'+str(slot));parcel=d['parcels'][pid];site=next(s for s in d['sites'].values() if s.get('parcel_id')==pid);x=sum(q[0] for q in parcel['polygon'])/4;lo=min(q[0] for q in parcel['polygon'])+2;hi=max(q[0] for q in parcel['polygon'])-2;front=min(q[1] for q in parcel['polygon'])+3;back=min(q[1] for q in site['polygon'])-2;patches={}
        for i,(left,right) in enumerate(((lo,x-4.2),(x+4.2,hi))):
            poly=[[left,front],[right,front],[right,back],[left,back]];saved=capture(poly,surface);yid=stable_id('yard',pid,'loading/'+str(i));patches[yid]={'version':VERSION,'yard_id':yid,'polygon':poly,'point_ids':[stable_id('ypt',yid,j) for j in range(4)],'surface':saved,'surface_hash':digest(saved),'support_token':token(d,pid),'material':'retaining','extensions':{}}
        parcel['yard']={'version':COLLECTION_VERSION,'patches':patches,'extensions':{}}
    env=EnvironmentDocument(d)
    from building_creator.application.commands.fences import propose
    for slot in range(2):
        pid=stable_id('parcel',owner,'industrial/plot/'+str(slot));sid=next(k for k,s in env.data['sites'].items() if s.get('parcel_id')==pid)
        p=propose(env,city,pid,'CREATE',edge=0,kit='METAL',material='DARK',height=1.6,inset=.3,gate_kind='SLIDE',gate_width=4.,gate_position=.5,site_id=sid,sample=sample)
        if p['blocked']:raise ValueError('공단 담장·대문 연결 초안: '+'; '.join(p['report']['reasons']))
        env=p['environment']
    return env,city,items
