"""Parcel attachment references, physical layout and safe access. No Blender API."""
import math,json
from functools import lru_cache
from types import SimpleNamespace
from building_creator.core.values import stable_id,digest,validate_id
from building_creator.core.regions import area,overlap,on,cross
from building_creator.core.parcels import contains_polygon,root,world_polygon
from building_creator.core.frames import point,forward_projection,inverse_projection

VERSION='1.10.0'
INTEGRAL_VERSION='1.49.0'
FLAGS=('locked','detached','user_modified','overrides')

def edges(parcel):
    return [(a,b) for a,b in zip(parcel['point_ids'],parcel['point_ids'][1:]+parcel['point_ids'][:1])]

def ordered_edges(p,f):
    by_pair={tuple(e['points']):(eid,e) for eid,e in f['edges'].items()}
    if len(by_pair)!=len(f['edges']) or set(by_pair)!=set(edges(p)):raise ValueError('담장 경계 구간 참조가 끊어졌습니다.')
    return [by_pair[pair] for pair in edges(p)]

def rectangle(a,b,half):
    length=math.dist(a[:2],b[:2]);u=[(b[i]-a[i])/length for i in (0,1)];n=[-u[1],u[0]]
    return [[p[i]+sign*half*n[i] for i in (0,1)] for p,sign in ((a,-1),(b,-1),(b,1),(a,1))]

def sample_points(part):
    """Measure the panel bay and the full-width footing under its terminal pier."""
    def section(a,b,footprint):
        return [a,[(a[i]+b[i])/2 for i in (0,1)],b,*footprint]
    a,b=part['a'],part['b']
    if part.get('joint_style')=='INTEGRAL':
        end=part['panel_end']
        return section(a,end,rectangle(a,end,.1))+section(end,b,rectangle(end,b,.1))
    return section(a,b,part['footprint'])

def offset_ring(p,f):
    poly=p['polygon'];sign=1 if area(poly)>0 else -1;lines=[]
    for i,(_,e) in enumerate(ordered_edges(p,f)):
        a,b=poly[i],poly[(i+1)%len(poly)];length=math.dist(a,b);u=[(b[k]-a[k])/length for k in (0,1)];n=[-sign*u[1],sign*u[0]]
        lines.append(([a[k]+n[k]*e['inset'] for k in (0,1)],u))
    out=[]
    for i,(b,v) in enumerate(lines):
        a,u=lines[i-1];den=u[0]*v[1]-u[1]*v[0]
        if abs(den)<1e-8:
            mapped=any('identity_fence_id' in e for e in f['edges'].values())
            if not mapped or sum(u[k]*v[k] for k in (0,1))<=0 or abs((b[0]-a[0])*u[1]-(b[1]-a[1])*u[0])>1e-8:raise ValueError('담장 코너의 일직선 중복점·되접힘·서로 다른 이격을 연결할 수 없습니다.')
            q=list(b)
        else:
            t=((b[0]-a[0])*v[1]-(b[1]-a[1])*v[0])/den;q=[a[k]+u[k]*t for k in (0,1)]
        if math.dist(q,poly[i])>4:raise ValueError('담장 코너 이격·꺾임이 너무 큽니다.')
        out.append(q)
    from building_creator.core.fence_seams import joins,endpoint
    for point_id in joins(f):
        out[p['point_ids'].index(point_id)]=endpoint({'parcels':{f['parcel_id']:p}},f,point_id,out)
    from building_creator.core.regions import validate_polygon
    validate_polygon(out)
    if not contains_polygon(poly,out):raise ValueError('이격 담장이 필지 범위를 벗어납니다.')
    return out,sign

def layout(d,f):
    if f.get('shared'):
        if any(e.get('joint_style','SEPARATE')!='SEPARATE' for e in f['edges'].values()):
            raise ValueError('공유 담장은 독립 기둥만 지원합니다: '+f['fence_id'])
        from building_creator.core.shared_fences import layout as shared_layout
        return shared_layout(d,f)
    p=d['parcels'][f['parcel_id']];ring,sign=offset_ring(p,f);items=[];edgevalues=ordered_edges(p,f);gate=f.get('gate')
    from building_creator.core.fence_seams import joins,plane,clip_polygon
    clips={}
    for point_id,join in joins(f).items():clips.setdefault(join['edge_id'],[]).append(plane(d,f,point_id))
    def add(eid,role,key,a,b,e,height=None):
        origin=e.get('identity_fence_id',f['fence_id'])
        length=math.dist(a,b);items.append({'part_id':stable_id('fpart',origin,key),'edge_id':eid,'role':role,'kit':e['kit'],'material':e['material'],'height':height or e['height'],'mode':e['mode'],'a':a,'b':b,'footprint':rectangle(a,b,.1),'length':length})
        if 'identity_fence_id' in e:items[-1]['identity_fence_id']=origin
        if clips.get(eid):
            items[-1]['boundary_clips']=clips[eid]
            for clip in clips[eid]:items[-1]['footprint']=clip_polygon(items[-1]['footprint'],clip)
            if len(items[-1]['footprint'])<3:raise ValueError('담장 절단 접합 부품이 퇴화했습니다: '+items[-1]['part_id'])
        if isinstance(key,tuple) and len(key)==2 and key[0]=='corner' and key[1] in joins(f):items[-1]['seam_point_id']=key[1]
    for i,(eid,e) in enumerate(edgevalues):
        style=e.get('joint_style','SEPARATE')
        if style not in ('SEPARATE','INTEGRAL'):
            raise ValueError('지원하지 않는 담장 기둥 접합 방식입니다: '+eid)
        if style=='INTEGRAL' and (clips or 'identity_fence_id' in e):
            raise ValueError('절단·재대응된 담장 구간에는 일체형 지주를 연결할 수 없습니다: '+eid)
        if e['omitted']:continue
        a,b=ring[i],ring[(i+1)%len(ring)];length=math.dist(a,b);u=[(b[k]-a[k])/length for k in (0,1)]
        at=lambda t:[a[k]+u[k]*t for k in (0,1)]
        intervals=[(0,length)]
        if gate and gate['edge_id']==eid:
            center=gate['position']*length;left=center-gate['width']/2-.1;right=center+gate['width']/2+.1
            if left<.5 or right>length-.5:raise ValueError('대문 양쪽 기둥·마감을 위한 경계 여유가 부족합니다.')
            intervals=[(0,left),(right,length)]
            for name,t in [('left',left),('right',right)]:add(eid,'END',(gate['gate_id'],name),at(t-.1),at(t+.1),e)
            add(eid,gate['kind'],gate['gate_id'],at(left+.1),at(right-.1),e)
            items[-1]['inward']=[-sign*u[1],sign*u[0]];items[-1]['gate']=gate
        for part,(lo,hi) in enumerate(intervals):
            count=max(1,math.ceil((hi-lo)/2.5));step=(hi-lo)/count
            if step-.2<.3:raise ValueError('대문·구간 끝의 패널 길이가 0.3m 미만입니다. 대문 위치·폭을 수정하세요.')
            for j in range(count):
                end=at(lo+(j+1)*step-.1)
                integral=style=='INTEGRAL' and j+1<count
                port=at(lo+(j+1)*step+.1) if integral else end
                add(eid,'PANEL',(eid,part,'panel',j),at(lo+j*step+.1),port,e)
                if integral:
                    # The profile is manufactured to the station increment. Retain
                    # the measured span and the scale of the endpoint arithmetic.
                    items[-1].update(joint_style=style,panel_end=end,design_pitch=step,
                                     station_scale=max(length,*map(abs,a),*map(abs,b)))
                if j and style=='SEPARATE':add(eid,'POST',(eid,part,'post',j),at(lo+j*step-.1),at(lo+j*step+.1),e)
        prev=edgevalues[i-1][1]
        role='END' if prev['omitted'] else 'CORNER'
        add(eid,role,('corner',p['point_ids'][i]),at(-.1),at(.1),e,max(e['height'],prev['height']) if not prev['omitted'] else e['height'])
        if edgevalues[(i+1)%len(edgevalues)][1]['omitted']:add(eid,'END',('corner',p['point_ids'][(i+1)%len(ring)]),at(length-.1),at(length+.1),e)
    if len(items)>1024:raise ValueError('담장 부품은 한 필지당 1,024개 이하입니다.')
    from building_creator.core.fence_topology import apply_routes
    items=apply_routes(f,items)
    from building_creator.core.fence_seams import support_envelope
    for part in items:
        if 'seam_point_id' in part:part['support_envelope']=support_envelope(d,f,part,part['seam_point_id'])
    return items

def support_token(d,f):
    if f.get('shared'):
        from building_creator.core.shared_fences import token
        return token(d,f)
    return _support_token(d,f)

def _support_token(d,f,bounds_cache=None):
    """Only physical dependencies near this attachment; no metadata or diagnostics."""
    from building_creator.core.environment import SpatialIndex
    from building_creator.core.access_surface import KEY as ACCESS_SURFACE,profile,physical
    from building_creator.core.industrial_service import physical as service_physical,KEY as SERVICE_CONNECTION
    pid=f['parcel_id'];p=d['parcels'][pid];pfid=p['frame_id'];frame=d['frames'][pfid]
    bounds=[min(v[i] for v in p['polygon']) for i in (0,1)]+[max(v[i] for v in p['polygon']) for i in (0,1)]
    if bounds_cache is not None:
        roots=bounds_cache.setdefault(('_roots',),{})
        def ground_of(g_id):
            res=roots.get(g_id)
            if res is None:res=root(d,g_id);roots[g_id]=res
            return res
        fwd_map=bounds_cache.setdefault(('_fwd',),{})
        inv_map=bounds_cache.setdefault(('_inv',),{})
        def fwd_of(fid):
            fn=fwd_map.get(fid)
            if fn is None:fn=forward_projection(d['frames'][fid]);fwd_map[fid]=fn
            return fn
        def inv_of(fid):
            fn=inv_map.get(fid)
            if fn is None:fn=inverse_projection(d['frames'][fid]);inv_map[fid]=fn
            return fn
        gid=ground_of(p['ground_id']);g=d['grounds'][gid]
        rkey=('_roads_idx',gid,pfid)
        road_idx=bounds_cache.get(rkey)
        if road_idx is None:
            inv=inv_of(pfid);road_idx=SpatialIndex()
            for k,r in d['roads'].items():
                if ground_of(r['ground_id'])!=gid:continue
                fwd=fwd_of(r['frame_id'])
                poly=[inv(fwd(v)) for v in r['points']]
                margin=r['width']/2+r.get('sidewalk',0)+r.get('blend',3)
                road_idx.insert(k,(min(v[0] for v in poly)-margin,min(v[1] for v in poly)-margin,
                                   max(v[0] for v in poly)+margin,max(v[1] for v in poly)+margin))
            bounds_cache[rkey]=road_idx
        skey=('_sites_idx',gid,pfid)
        site_idx=bounds_cache.get(skey)
        if site_idx is None:
            inv=inv_of(pfid);site_idx=SpatialIndex()
            for k,s in d['sites'].items():
                if ground_of(s['ground_id'])!=gid:continue
                fwd=fwd_of(s['frame_id'])
                poly=[inv(fwd(v)) for v in s['polygon']+s.get('access',[])]
                margin=max(3,s.get('blend',3))+2
                site_idx.insert(k,(min(v[0] for v in poly)-margin,min(v[1] for v in poly)-margin,
                                   max(v[0] for v in poly)+margin,max(v[1] for v in poly)+margin))
            bounds_cache[skey]=site_idx
        road_keys=road_idx.query(bounds)
        site_keys=site_idx.query(bounds)
        stkey=('_strokes',gid)
        strokes=bounds_cache.get(stkey)
        if strokes is None:
            strokes=[s for s in d['strokes'] if ground_of(s['ground_id'])==gid]
            bounds_cache[stkey]=strokes
        jkey=('_j_by_road',)
        j_by_road=bounds_cache.get(jkey)
        if j_by_road is None:
            j_by_road={}
            for jid,j in d.get('road_junctions',{}).items():
                for m in j['members']:j_by_road.setdefault(m['road_id'],[]).append(jid)
            bounds_cache[jkey]=j_by_road
        jids=sorted(set().union(*(j_by_road.get(k,()) for k in road_keys))) if road_keys else ()
        junctions=[d['road_junctions'][jid] for jid in jids]
    else:
        gid=root(d,p['ground_id']);g=d['grounds'][gid]
        inv=inverse_projection(frame);fwd_map={}
        def fwd_of(fid):
            fn=fwd_map.get(fid)
            if fn is None:fn=forward_projection(d['frames'][fid]);fwd_map[fid]=fn
            return fn
        def near(item,poly,margin):
            fwd=fwd_of(item['frame_id']);pts=[inv(fwd(v)) for v in poly]
            box=[min(v[i] for v in pts) for i in (0,1)]+[max(v[i] for v in pts) for i in (0,1)]
            return all(box[i+2]+margin>=bounds[i] and box[i]-margin<=bounds[i+2] for i in (0,1))
        road_keys=[k for k,r in sorted(d['roads'].items()) if root(d,r['ground_id'])==gid and near(r,r['points'],r['width']/2+r.get('sidewalk',0)+r.get('blend',3))]
        site_keys=[k for k,s in sorted(d['sites'].items()) if root(d,s['ground_id'])==gid and near(s,s['polygon']+s.get('access',[]),max(3,s.get('blend',3))+2)]
        strokes=[s for s in d['strokes'] if root(d,s['ground_id'])==gid]
        road_set=set(road_keys)
        junctions=[j for _,j in sorted(d.get('road_junctions',{}).items()) if any(m['road_id'] in road_set for m in j['members'])]
    roads=[(k,{v:r.get(v) for v in ('points','surface_version','blend')},r['width']/2+r.get('sidewalk',0)) for k in road_keys for r in (d['roads'][k],)]
    sites=[]
    for k in site_keys:
        s=d['sites'][k];svc=service_physical(d,k)
        sites.append((k,{**{v:s.get(v) for v in ('polygon','height','access','blend')},**({'access_terrain_start':s['access_terrain_start']} if 'access_terrain_start' in s else {}),**({ACCESS_SURFACE:physical(s)} if profile(s) is not None else {}),**({SERVICE_CONNECTION:svc} if svc else {})}))
    physical_ground={k:v for k,v in g.items() if k not in (*FLAGS,'extensions','name','owner_id','frame_id')}
    return digest([physical_ground,roads,sites,strokes,junctions])

def access(d,f,parts,*,measure=False):
    gate=f.get('gate')
    if not gate:return
    p=d['parcels'][f['parcel_id']];s=d['sites'].get(gate['site_id'])
    if not s or s.get('parcel_id')!=f['parcel_id'] or any(s.get(k)!=f[k] for k in ('owner_id','frame_id','ground_id')):raise ValueError('대문의 기존 대지·필지 진입 참조가 끊어졌습니다.')
    from building_creator.core.road_frontage import KEY,resolve
    front=p.get('extensions',{}).get(KEY)
    if not front:raise ValueError('대문 연결에는 명시적인 도로 전면 참조가 필요합니다.')
    resolve(d['roads'].get(front['road_id']),front)
    path=s.get('access',[])
    if len(path)<2 or math.dist(path[0][:2],front['entry']['road_edge'])>.05:raise ValueError('대지 진입로·도로 전면 연결이 일치하지 않습니다.')
    part=next((v for v in parts if v['role'] in ('SWING','SLIDE')),None)
    if not part:raise ValueError('대문 구간이 생략됐습니다.')
    a,b=part['a'],part['b'];length=part['length'];u=[(b[k]-a[k])/length for k in (0,1)];n=part['inward'];hits=[]
    pass_half=1.05
    from building_creator.core.access_surface import half_width
    for index,(x,y) in enumerate(zip(path,path[1:])):
        dx=sum((x[k]-a[k])*n[k] for k in (0,1));dy=sum((y[k]-a[k])*n[k] for k in (0,1))
        if dx*dy>0 or abs(dy-dx)<1e-9:continue
        t=-dx/(dy-dx);q=[x[k]+t*(y[k]-x[k]) for k in range(3)];along=sum((q[k]-a[k])*u[k] for k in (0,1))
        pass_half=half_width(s,index,clearance=True)
        if not pass_half<=along<=length-pass_half:raise ValueError('대문 통과 폭이 기존 진입로의 실제 통과 여유를 포함하지 못합니다: '+str(pass_half*2)+'m / '+gate['gate_id'])
        hits.append(q)
    if len(hits)!=1:raise ValueError('선택 대문 경계와 기존 진입 경로를 유일하게 연결할 수 없습니다.')
    if measure:gate['level']=hits[0][2]
    elif abs(gate['level']-hits[0][2])>.001:raise ValueError('대문 접합 높이가 기존 진입로 보호 높이와 다릅니다.')
    if gate['kind']=='SWING':corners=[a,b,[b[k]+n[k]*(length/2+.25) for k in (0,1)],[a[k]+n[k]*(length/2+.25) for k in (0,1)]]
    else:corners=[[a[k]+u[k]*t+n[k]*h for k in (0,1)] for t,h in ((0,0),(2*length+.3,0),(2*length+.3,.5),(0,.5))]
    from building_creator.core.fence_assets import KEY as FENCE_ASSETS
    copied=f.get('extensions',{}).get(FENCE_ASSETS,{}).get('panels',{}).get(part['part_id'])
    if copied:
        from building_creator.core.gate_asset_motion import sweep
        sign=1 if -u[1]*n[0]+u[0]*n[1]>0 else -1
        motion=sweep(copied,length,gate['kind'],sign);along=sum((hits[0][k]-a[k])*u[k] for k in (0,1))
        for group,(lo,hi) in motion['opened_x'].items():
            if lo<along+pass_half and hi>along-pass_half:raise ValueError('열린 사용자 대문이 기존 진입로 통과 공간을 막습니다: '+part['part_id']+' / '+group)
        low,high=motion['bounds'];ylow,yhigh=sorted((low[1]*sign,high[1]*sign))
        base_y=length/2+.25 if gate['kind']=='SWING' else .5;base_x=length if gate['kind']=='SWING' else 2*length+.3
        x0,x1=min(0,low[0]),max(base_x,high[0]);y0,y1=min(0,ylow),max(base_y,yhigh)
        corners=[[a[k]+u[k]*x+n[k]*y for k in (0,1)] for x,y in ((x0,y0),(x1,y0),(x1,y1),(x0,y1))]
    if not contains_polygon(p['polygon'],corners):raise ValueError('대문 여닫이·미닫이 이동 여유가 필지 밖입니다.')
    part['clearance_polygon']=corners

def collisions(d,f,parts):
    return _collisions(d,f,parts,{})

def _collisions(d,f,parts,by_frame):
    from bisect import bisect_left,bisect_right
    from building_creator.core.environment import polygon_distance,SpatialIndex
    from building_creator.core.vegetation import rows,plant_radius
    from building_creator.core.fence_assets import KEY as FENCE_ASSETS
    from building_creator.core.shared_fences import contains as shared_contains
    p=d['parcels'][f['parcel_id']];frame=d['frames'][f['frame_id']]
    # One synchronous pure check: the same pad/path/plant must not be
    # transformed again for every panel. Keep deterministic candidate order
    # and perform every narrow-phase check; no cache survives this call.
    state=by_frame.setdefault(f['frame_id'],{})
    roots=by_frame.setdefault('_roots',{})
    fwd_map=by_frame.setdefault('_fwd',{})
    def ground_of(g_id):
        res=roots.get(g_id)
        if res is None:res=root(d,g_id);roots[g_id]=res
        return res
    def fwd_of(fid):
        fn=fwd_map.get(fid)
        if fn is None:fn=forward_projection(d['frames'][fid]);fwd_map[fid]=fn
        return fn
    inv=state.get('inv')
    if inv is None:inv=inverse_projection(frame);state['inv']=inv
    gid=ground_of(f['ground_id'])
    def prepared(poly):
        from building_creator.core.regions import triangles
        # Keep the original triangulation/error check even for a remote pad.
        # A broad phase may skip clipping, never accept an invalid polygon.
        triangles(poly)
        return poly,tuple(min(q[i] for q in poly) for i in (0,1)),tuple(max(q[i] for q in poly) for i in (0,1))
    def hits(poly,lo,hi,target):
        other,a,b=target
        return not any(hi[i]<a[i] or b[i]<lo[i] for i in (0,1)) and overlap(poly,other)>1e-7
    pad_key=('pad_index',gid)
    pad_bundle=state.get(pad_key)
    if pad_bundle is None:
        pad_index=SpatialIndex();site_polygons={};ground_sites=[]
        for sid,s in d['sites'].items():
            if ground_of(s['ground_id'])!=gid:continue
            ground_sites.append((sid,s))
            sfwd=fwd_of(s['frame_id'])
            target=prepared([inv(sfwd(q)) for q in s['polygon']])
            site_polygons[sid]=target
            pad_index.insert(sid,(target[1][0],target[1][1],target[2][0],target[2][1]))
        pad_bundle=(pad_index,site_polygons,ground_sites)
        state[pad_key]=pad_bundle
    pad_index,site_polygons,ground_sites=pad_bundle
    path_key=('path_index',gid)
    def get_paths():
        bundle=state.get(path_key)
        if bundle is None:
            path_index=SpatialIndex();site_paths={}
            from building_creator.core.access_surface import profile
            for sid,s in ground_sites:
                sfwd=fwd_of(s['frame_id'])
                if profile(s) is not None:
                    from building_creator.core.access import clearance
                    from building_creator.core.vehicle_entry import derived
                    entry=derived(d,s);polygons=clearance(s)+([entry['paving_polygon']] if entry else [])
                    corridors=[prepared([inv(sfwd(q)) for q in poly]) for poly in polygons]
                else:
                    path=[inv(sfwd(q)) for q in s.get('access',[])]
                    corridors=[prepared(rectangle(a,b,1.05)) for a,b in zip(path,path[1:]) if math.dist(a[:2],b[:2])>1e-8]
                site_paths[sid]=corridors
                if corridors:
                    path_index.insert(sid,(min(c[1][0] for c in corridors),min(c[1][1] for c in corridors),
                                           max(c[2][0] for c in corridors),max(c[2][1] for c in corridors)))
            bundle=(path_index,site_paths)
            state[path_key]=bundle
        return bundle
    copied_panels=f.get('extensions',{}).get(FENCE_ASSETS,{}).get('panels',{})
    gate_site_id=f.get('gate',{}).get('site_id')
    for v in parts:
        poly=v.get('clearance_polygon',v['footprint']);lo=[min(q[i] for q in poly) for i in (0,1)];hi=[max(q[i] for q in poly) for i in (0,1)]
        if not (shared_contains(d,f,poly) if f.get('shared') else contains_polygon(p['polygon'],poly)):raise ValueError('담장 부품·통과 여유가 필지 범위 밖입니다: '+v['part_id'])
        pbox=(lo[0],lo[1],hi[0],hi[1])
        pad_cands=pad_index.query(pbox)
        copied_gate=v['role'] in ('SWING','SLIDE') and v['part_id'] in copied_panels
        check_corridor=v['role'] not in ('SWING','SLIDE') or copied_gate
        if check_corridor:
            path_index,site_paths=get_paths()
            path_cands=path_index.query(pbox)
            cands=sorted(set(pad_cands)|set(path_cands)) if path_cands else pad_cands
        else:
            cands=pad_cands
        for sid in cands:
            if hits(poly,lo,hi,site_polygons[sid]):raise ValueError('담장·대문 통과 여유가 보호 대지와 충돌합니다: '+sid+' / '+v['part_id'])
            # Gate leaves reserve motion beside the access. Every solid fence
            # part must leave the established 2.1m access corridor unobstructed.
            if v['role'] not in ('SWING','SLIDE') or (copied_gate and sid!=gate_site_id):
                if any(hits(poly,lo,hi,corridor) for corridor in site_paths.get(sid,())):raise ValueError('담장이 기존 진입로 통과 공간을 막습니다: '+sid+' / '+v['part_id'])
        def test(q,radius,row):
            if all(lo[i]-radius<q[i]<hi[i]+radius for i in (0,1)) and polygon_distance(*q[:2],poly)<radius-1e-6:raise ValueError('담장·대문 여유가 기존 식생과 충돌합니다: '+str(row[6] if len(row)>6 else digest(row)))
        if 'plants' not in state:
            entries=[]
            for settings in d['vegetation'].values():
                vfwd=fwd_of(settings['frame_id'])
                for kind,row in rows(settings):
                    q=inv(vfwd(row[:3]));radius=plant_radius(kind,row[3]);test(q,radius,row);entries.append((q,radius,row))
            order=sorted(range(len(entries)),key=lambda i:entries[i][0][0]);state['plants']=(entries,order,[entries[i][0][0] for i in order],max((r for _,r,_ in entries),default=0))
        else:
            entries,order,xs,r=state['plants'];left=bisect_left(xs,lo[0]-r);right=bisect_right(xs,hi[0]+r)
            for index in sorted(i for i in order[left:right] if lo[1]-r<=entries[i][0][1]<=hi[1]+r):test(*entries[index])

def validate(document):
    if document._local or not document.data.get('fences'):return
    # UI selectors repeatedly deserialize identical authority. Cache successful
    # PURE validation of exact immutable bytes, never RNA or document objects.
    # Any change anywhere in the authority invalidates this bounded cache.
    from building_creator.core.values import canonical_json
    _validated(canonical_json(document.data))

@lru_cache(maxsize=4)
def _validated(raw):
    _validate(SimpleNamespace(data=json.loads(raw),_local=False))

def _validate(document):
    from building_creator.core.environment import version_at_least,SpatialIndex,bounds_of
    d=document.data
    if document._local:return
    fences=d.get('fences',{});seen=set();support_bounds={};collision_frames={};parcel_polygons={};parcel_index=None;fwd_frames={}
    def fwd_of(fid):
        fn=fwd_frames.get(fid)
        if fn is None:fn=forward_projection(d['frames'][fid]);fwd_frames[fid]=fn
        return fn
    if fences and not version_at_least(d['version'],VERSION):raise ValueError('담장에는 명시적인 Environment 1.10 전환이 필요합니다.')
    for fid,f in fences.items():
        validate_id(fid,'fenc')
        if any(e.get('joint_style')=='INTEGRAL' for e in f['edges'].values()) and d['version']!=INTEGRAL_VERSION:
            raise ValueError('일체형 지주 패널에는 명시적인 Environment 1.49 전환이 필요합니다.')
        if f.get('shared'):
            from building_creator.core.shared_fences import validate as validate_shared
            validate_shared(d,fid,f,bounds_cache=support_bounds)
            from building_creator.core.fence_assets import checked
            checked(f,layout(d,f));continue
        p=d.get('parcels',{}).get(f['parcel_id'])
        if f['fence_id']!=fid:raise ValueError('담장 ID가 일치하지 않습니다.')
        if not p or f['boundary_snapshot']!={'polygon':p['polygon'],'point_ids':p['point_ids']}:raise ValueError('담장·대문 부착물을 보존할 수 없는 필지 경계/분할/병합입니다: '+fid+' / '+f['parcel_id'])
        if f['parcel_id'] in seen:raise ValueError('같은 필지의 담장 중복 생성입니다.')
        seen.add(f['parcel_id'])
        if any(f[k]!=p[k] for k in ('frame_id','owner_id','ground_id','region_id')):raise ValueError('담장 소유권·프레임·지면·구역 참조가 일치하지 않습니다.')
        ordered_edges(p,f)
        pt_index={k:idx for idx,k in enumerate(p['point_ids'])}
        fwd=fwd_of(f['frame_id'])
        for eid,e in f['edges'].items():
            validate_id(eid,'fed')
            if e['kit'] not in ('CONCRETE','METAL','WOOD') or e['material'] not in ('LIGHT','DARK','RED') or e['mode'] not in ('FOLLOW','STEP') or not .5<=e['height']<=2 or not .15<=e['inset']<=2:raise ValueError('담장 키트·재질·높이(0.5–2m)·이격(0.15–2m)·경사 구성이 범위 밖입니다.')
            if e['omitted']:continue
            a,b=p['polygon'][pt_index[e['points'][0]]],p['polygon'][pt_index[e['points'][1]]]
            wa,wb=fwd(a),fwd(b)
            if parcel_index is None:
                parcel_index=SpatialIndex()
                for pid,other in d['parcels'].items():
                    ofwd=fwd_of(other['frame_id'])
                    poly=[ofwd(q) for q in other['polygon']]
                    parcel_polygons[pid]=poly
                    parcel_index.insert(pid,bounds_of(poly,1e-3))
            ebox=(min(wa[0],wb[0])-1e-3,min(wa[1],wb[1])-1e-3,max(wa[0],wb[0])+1e-3,max(wa[1],wb[1])+1e-3)
            for pid in parcel_index.query(ebox):
                if pid==f['parcel_id']:continue
                poly=parcel_polygons[pid]
                for x,y in zip(poly,poly[1:]+poly[:1]):
                    if abs(cross(wa,wb,x))<1e-7 and abs(cross(wa,wb,y))<1e-7:
                        axis=max(range(2),key=lambda k:abs(wb[k]-wa[k]))
                        if min(max(wa[axis],wb[axis]),max(x[axis],y[axis]))-max(min(wa[axis],wb[axis]),min(x[axis],y[axis]))>.01:raise ValueError('공유 경계 공동 편집은 지원하지 않습니다. 해당 구간을 생략하세요. 중복 담장 차단: '+fid+' / '+f['parcel_id']+' / '+pid+' / '+eid)
        if f.get('gate'):
            gate=f['gate'];validate_id(gate['gate_id'],'gate')
            if gate['kind'] not in ('SWING','SLIDE') or not 2.1<=gate['width']<=4 or not .05<=gate['position']<=.95:raise ValueError('대문 폭은 2.1–4m, 구간 위치는 0.05–0.95입니다.')
        if f['support_token']!=_support_token(d,f,support_bounds):raise ValueError('담장 접지·보호 높이 의존성이 변경됩니다. 먼저 담장을 명시적으로 제거/다시 연결하세요: '+fid)
        parts=layout(d,f);access(d,f,parts)
        validate_parts(f,parts)
        from building_creator.core.fence_assets import checked
        checked(f,parts,allow_seam=True)
        _collisions(d,f,parts,collision_frames)
    from building_creator.core.fence_asset_seams import validate as validate_asset_seams
    validate_asset_seams(d)


def validate_parts(f,parts):
    if set(f['samples'])!={p['part_id'] for p in parts}:raise ValueError('담장 실측 접지 기록이 누락됐습니다.')
    for part in parts:
        samples=f['samples'][part['part_id']]
        integral=part.get('joint_style')=='INTEGRAL'
        if len(samples)!=(14 if integral else 3+len(part['footprint'])) or any(type(z) not in (int,float) or not math.isfinite(z) for z in samples):raise ValueError('담장 실측 접지 값이 유효하지 않습니다.')
        bay=samples[:7] if integral else samples
        length=math.dist(part['a'],part['panel_end']) if integral else part['length']
        grade=abs(bay[2]-bay[0])/length
        if part['role']=='PANEL' and ((part['mode']=='FOLLOW' and (grade>.15 or abs(bay[1]-(bay[0]+bay[2])/2)>.12)) or (part['mode']=='STEP' and max(samples)-min(samples)>.25)):raise ValueError('경사 추종은 15%·중간 굴곡 0.12m, 계단식은 부품 높이 차 0.25m까지입니다: '+part['part_id'])
        if max(samples)-min(samples)>.8:raise ValueError('기둥 접지 높이 차가 0.8m를 초과합니다.')
        if 'seam_point_id' in part:
            envelope=part.get('support_envelope')
            if envelope is None or envelope[1]-envelope[0]>.8:raise ValueError('절단 접합 기둥 양쪽의 실제 접지 기록·높이 여유를 보존할 수 없습니다: '+part['part_id'])
