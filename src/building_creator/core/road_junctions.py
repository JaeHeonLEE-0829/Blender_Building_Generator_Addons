"""Explicit orthogonal T/cross topology and non-overlapping surface construction.

Authority is Environment.road_junctions; projection fields are never serialized.
"""
from copy import deepcopy
import math
from building_creator.core.values import validate_id
from building_creator.core.roads import identities
from building_creator.core.regions import area,overlap

VERSION='1.9.0'

def basis(d,j):
    a=d['roads'][j['members'][0]['road_id']];m=j['members'][0]
    i=identities(a,m['road_id'])[1].index(m['segment_id']);p,q=a['points'][i:i+2]
    length=math.dist(p[:2],q[:2]);u=[(q[k]-p[k])/length for k in (0,1)]
    return u,[-u[1],u[0]]

def coordinates(p,c,u,v):return [sum((p[k]-c[k])*w[k] for k in (0,1)) for w in (u,v)]
def position(x,y,z,c,u,v):return [c[k]+x*u[k]+y*v[k] for k in (0,1)]+[z]

def shape(d,j):
    u,v=basis(d,j);a,b=[d['roads'][m['road_id']] for m in j['members']]
    hx=b['width']/2+b.get('sidewalk',0);hy=a['width']/2+a.get('sidewalk',0)
    c=j['center'];poly=[position(x,y,c[2],c,u,v)[:2] for x,y in ((-hx,-hy),(hx,-hy),(hx,hy),(-hx,hy))]
    return u,v,hx,hy,poly

def validate(document):
    from building_creator.core.environment import version_at_least
    d=document.data;seen=set()
    if d.get('road_junctions') and not version_at_least(d['version'],'1.8.0') and not document._local:raise ValueError('교차로에는 Environment 1.8 이상이 필요합니다.')
    for jid,j in sorted(d.get('road_junctions',{}).items()):
        validate_id(jid,'rjct')
        if j.get('kind') not in ('T','CROSS') or len(j.get('members',[]))!=2:raise ValueError('직교 T자·십자 두 도로만 지원합니다: '+jid)
        c=j.get('center');members=j['members']
        if not isinstance(c,list) or len(c)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in c):raise ValueError('교차로 접합 XYZ가 잘못됐습니다.')
        if members[0]['road_id']==members[1]['road_id']:raise ValueError('서로 다른 두 도로를 선택하세요.')
        pair=frozenset((m['road_id'],m['segment_id']) for m in members)
        if pair in seen:raise ValueError('두 도로의 중복 교차로는 지원하지 않습니다.')
        seen.add(pair)
        for n,m in enumerate(members):
            r=d['roads'].get(m['road_id'])
            if not r or m['segment_id'] not in r.get('segment_ids',[]):raise ValueError('교차로 도로·구간 참조가 끊어졌습니다: '+jid)
            if any(r.get(k)!=j.get(k) for k in ('owner_id','frame_id','ground_id','region_id')):raise ValueError('교차로의 구역·지면·소유자·프레임이 다릅니다. 공동 편집은 후속입니다.')
            if not .5<=r['width']<=30 or not 0<=r.get('sidewalk',0)<=5:raise ValueError('교차로 도로 폭 0.5–30m, 한쪽 보도 0–5m만 지원합니다.')
            i=r['segment_ids'].index(m['segment_id']);p,q=r['points'][i:i+2]
            from building_creator.core.road_curves import curved
            if curved(r,m['segment_id']):raise ValueError('교차로 접근 구간은 직선이어야 합니다. 선택 곡선을 자동으로 펴지 않습니다: '+jid+' / '+m['segment_id'])
            from building_creator.core.environment import segment_distance
            dist,t=segment_distance(*c[:2],p,q)
            if dist>1e-6:raise ValueError('교차점이 명시한 도로 구간 위에 없습니다.')
            if n==1 and j['kind']=='T':
                pi=r['point_ids'].index(m.get('point_id','')) if m.get('point_id') in r['point_ids'] else -1
                if pi not in (0,len(r['points'])-1) or math.dist(r['points'][pi][:2],c[:2])>1e-6:raise ValueError('T자 가지 도로의 명시적 끝점 연결이 끊어졌습니다.')
            elif not 1e-6<t<1-1e-6:raise ValueError('관통 도로의 교차점은 선택 구간 내부여야 합니다.')
        u,v,hx,hy,poly=shape(d,j)
        b=d['roads'][members[1]['road_id']];i=b['segment_ids'].index(members[1]['segment_id']);p,q=b['points'][i:i+2];length=math.dist(p[:2],q[:2])
        if abs(sum((q[k]-p[k])*u[k] for k in (0,1)))/length>1e-6:raise ValueError('현재 교차로는 90도 직교 연결만 지원합니다. 각도를 추측해 바꾸지 않습니다.')
        for oid,other in d.get('road_junctions',{}).items():
            if oid==jid:continue
            if pair==frozenset((m['road_id'],m['segment_id']) for m in other['members']):raise ValueError('두 구간의 중복 교차로입니다: '+jid+' / '+oid)
            if overlap(poly,shape(d,other)[4])>1e-7 and j['frame_id']==other['frame_id']:raise ValueError('교차부 영역이 겹칩니다: '+jid+' / '+oid)
            if d['version']=='1.8.0' and any(m['road_id']==m2['road_id'] for m in members for m2 in other['members']):raise ValueError('복수 교차로에는 Environment 1.9 전환이 필요합니다.')
    for rid,r in project(d).items():
        for i,anchors in sections(r):
            for a,b in zip(anchors,anchors[1:]):
                gap=b[0]-a[0]
                if a[2] and a[2]==b[2]:continue  # Flat interior owned by one junction.
                ids=' / '.join(str(x) for x in (rid,a[2],b[2]) if x)
                if gap<1-1e-7:raise ValueError('교차부·접근 영역이 너무 가깝거나 겹칩니다. 최소 1m: '+ids)
                if abs(b[1]-a[1])/gap>.10+1e-8:raise ValueError('인접 교차로·접근 종단 경사가 10%를 넘습니다: '+ids)

def sections(r):
    """Ordered segment constraints; no ID, insertion order or generated point owns height."""
    js=r.get('_junctions',([r['_junction']] if '_junction' in r else []))
    for i,sid in enumerate(r.get('segment_ids',[])):
        gates=[a for a in js if a['segment_id']==sid]
        if not gates:continue
        p,q=r['points'][i:i+2];length=math.dist(p[:2],q[:2]);axis=[(q[k]-p[k])/length for k in (0,1)]
        spans=[]
        for a in gates:
            t=sum((a['center'][k]-p[k])*axis[k] for k in (0,1));extent=a['extent']
            if (t>1e-6 and t-extent<1-1e-7) or (t<length-1e-6 and length-t-extent<1-1e-7):raise ValueError('교차부 바깥 접근 구간은 최소 1m 필요합니다: '+a['id'])
            spans.append((max(0,t-extent),min(length,t+extent),a['center'][2],a['id']))
        anchors=[(0,p[2],None)]
        for lo,hi,z,jid in sorted(spans):
            if lo<=1e-8:anchors[0]=(0,z,jid)
            else:anchors.append((lo,z,jid))
            anchors.append((hi,z,jid))
        if anchors[-1][0]<length-1e-8:anchors.append((length,q[2],None))
        yield i,anchors

def project(d):
    """Pure derived road projection, including flat gates and clipping masks."""
    roads=deepcopy(d['roads'])
    for jid,j in sorted(d.get('road_junctions',{}).items()):
        u,v,hx,hy,poly=shape(d,j)
        for n,m in enumerate(j['members']):
            roads[m['road_id']].setdefault('_junctions',[]).append({'id':jid,'center':j['center'],'axis':u if n==0 else v,'extent':hx if n==0 else hy,'segment_id':m['segment_id'],'mask':poly})
    for r in roads.values():
        if len(r.get('_junctions',[]))==1:r['_junction']=r.pop('_junctions')[0]
        elif '_junctions' in r:
            r['_junctions'].sort(key=lambda a:(r['segment_ids'].index(a['segment_id']),tuple(a['center'])))
    return roads


def laid(d,rid):
    """One road as it is actually laid: flat through every junction it takes part in.

    The same projection as project(), for a single road and without copying the rest.
    """
    r=d['roads'][rid];gates=[]
    for jid,j in sorted(d.get('road_junctions',{}).items()):
        for n,m in enumerate(j['members']):
            if m['road_id']!=rid:continue
            u,v,hx,hy,poly=shape(d,j)
            gates.append({'id':jid,'center':j['center'],'axis':u if n==0 else v,'extent':hx if n==0 else hy,'segment_id':m['segment_id'],'mask':poly})
    if not gates:return r
    if len(gates)==1:return surface_road({**r,'_junction':gates[0]})
    gates.sort(key=lambda a:(r['segment_ids'].index(a['segment_id']),tuple(a['center'])))
    return surface_road({**r,'_junctions':gates})


def road_contact_reasons(d,affected):
    """Every affected pair may overlap only inside its explicit junction masks."""
    from building_creator.core.frames import point
    from building_creator.core.environment import road_strips
    from building_creator.core.road_curves import transform
    from building_creator.core.ground_surface import polygon_area,clip_halfplane
    from building_creator.core.regions import meet
    world=lambda r:transform(r,lambda p:point(d['frames'][r['frame_id']],p))
    all_roads=sorted(d['roads']);reasons=[]
    for i,rid in enumerate(all_roads):
        for oid in all_roads[i+1:]:
            if rid not in affected and oid not in affected:continue
            pair={rid,oid};allowed=[]
            for key,value in sorted(d.get('road_junctions',{}).items()):
                if {m['road_id'] for m in value['members']}==pair:
                    frame=d['frames'][value['frame_id']];allowed.append([point(frame,p)[:2] for p in shape(d,value)[4]])
            for x in road_strips(world(d['roads'][rid])):
                for y in road_strips(world(d['roads'][oid])):
                    piece=x
                    for p,q in zip(y,y[1:]+y[:1]):piece=clip_halfplane(piece,p,q)
                    pieces=[[*[list(p)+[0] for p in piece]]]
                    for mask in allowed:pieces=[part for poly in pieces for part in subtract(poly,mask)]
                    from building_creator.core.road_connections import boundary_contact_allowed
                    if any(polygon_area(poly)>1e-7 for poly in pieces) or (not allowed and any(meet(p,q,r,s) and not boundary_contact_allowed(d,rid,oid,p,q,r,s) for p,q in zip(x,x[1:]+x[:1]) for r,s in zip(y,y[1:]+y[:1]))):reasons.append('명시한 교차부 밖의 도로가 교차·접촉합니다: '+rid+' / '+oid)
    return reasons

def surface_road(r):
    from building_creator.core.road_curves import segments,curved,sample,controls,KEY
    if segments(r) and ('_junction' in r or '_junctions' in r):
        constraints=dict(sections(r));points=[]
        for i,(p,q) in enumerate(zip(r['points'],r['points'][1:])):
            sid=r['segment_ids'][i];anchors=constraints.get(i)
            if curved(r,sid):
                if anchors:raise ValueError('곡선 교차로 접근 구간을 추측해 연결하지 않습니다: '+sid)
                row=sample(*(tuple(v) for v in (p,*controls(r,sid),q)))
            elif anchors:
                length=math.dist(p[:2],q[:2]);row=[[(p[k]+(q[k]-p[k])*t/length) for k in (0,1)]+[z] for t,z,_ in anchors]
            else:row=[p,q]
            points.extend([list(v) for v in (row if not points else row[1:])])
        return {**r,'points':points,'extensions':{k:v for k,v in r.get('extensions',{}).items() if k!=KEY},'_curve_surface':True}
    if '_junctions' in r:
        constraints=dict(sections(r));points=[]
        for i,(p,q) in enumerate(zip(r['points'],r['points'][1:])):
            anchors=constraints.get(i);length=math.dist(p[:2],q[:2])
            row=([[(p[k]+(q[k]-p[k])*t/length) for k in (0,1)]+[z] for t,z,_ in anchors] if anchors else [p,q])
            points.extend(row if not points else row[1:])
        return {**r,'points':points}
    if '_junction' not in r:return r
    a=r['_junction'];i=r['segment_ids'].index(a['segment_id']);p,q=r['points'][i:i+2];c=a['center'];axis=a['axis'];extent=a['extent']
    if p[2]==q[2]==c[2]:return r
    dots=[sum((w[k]-c[k])*axis[k] for k in (0,1)) for w in (p,q)]
    insert=[]
    for t in (-extent,extent):
        if min(dots)<t<max(dots):insert.append(position(t,0,c[2],c,axis,[-axis[1],axis[0]]))
    if dots[0]>dots[1]:insert.reverse()
    points=deepcopy(r['points'])
    for k in (i,i+1):
        if math.dist(points[k][:2],c[:2])<1e-6:points[k][2]=c[2]
    points[i+1:i+1]=insert
    return {**r,'points':points}

def clip3(poly,a,b,inside=True):
    if not poly:return []
    def side(p):return ((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]))*(1 if inside else -1)
    out=[];previous=poly[-1];dp=side(previous)
    for p in poly:
        ds=side(p)
        if (ds>=-1e-9)!=(dp>=-1e-9):
            t=dp/(dp-ds);out.append([previous[k]+t*(p[k]-previous[k]) for k in range(3)])
        if ds>=-1e-9:out.append(p)
        previous,dp=p,ds
    return out

def subtract(poly,mask):
    remaining=poly;out=[]
    for a,b in zip(mask,mask[1:]+mask[:1]):
        # A face coplanar with the cutting plane is not wholly outside.
        # Keep it for the remaining planes so only its exterior ends survive.
        # Otherwise an entire long curb can remain across the open gate.
        if all(abs((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]))<=1e-9 for p in remaining):continue
        part=clip3(remaining,a,b,False)
        if len(part)>=3:out.append(part)
        remaining=clip3(remaining,a,b)
        if not remaining:break
    return out

def clipped(mesh,mask):
    vertices=[];faces=[];roles=[]
    def covered(poly):
        # Subtraction uses inclusive halfplanes. A vertical curb exactly on a
        # cut boundary otherwise survives on both sides and blocks a road gate.
        # The junction owns every face wholly within its closed footprint.
        return all((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])>=-1e-9
                   for p in poly for a,b in zip(mask,mask[1:]+mask[:1]))
    for f,role in zip(mesh['faces'],mesh['face_materials']):
        for p in subtract([mesh['vertices'][i] for i in f],mask):
            if covered(p):continue
            offset=len(vertices);vertices.extend(p)
            for k in range(1,len(p)-1):
                a,b,c=p[0],p[k],p[k+1];u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
                if sum((u[(i+1)%3]*v[(i+2)%3]-u[(i+2)%3]*v[(i+1)%3])**2 for i in range(3))<1e-18:continue
                faces.append([offset,offset+k,offset+k+1]);roles.append(role)
    return {**mesh,'vertices':vertices,'faces':faces,'face_materials':roles}

def geometry(d,j):
    if j.get('crossings'):
        from building_creator.core.road_crossings import surface_geometry
        return surface_geometry(d,j)
    u,v,hx,hy,poly=shape(d,j);a,b=[d['roads'][m['road_id']] for m in j['members']];ax=a['width']/2;by=b['width']/2;c=j['center']
    branch=0
    if j['kind']=='T':
        m=j['members'][1];i=b['segment_ids'].index(m['segment_id']);branch=1 if sum(coordinates(p,c,u,v)[1] for p in b['points'][i:i+2])>0 else -1
    xs=sorted(set((-hx,-by,by,hx)));ys=sorted(set((-hy,-ax,0,ax,hy)));cells={};vertices=[];faces=[];roles=[]
    materials=['asphalt','sidewalk','curb','retaining']
    def face(p,role):
        offset=len(vertices);vertices.extend([position(x,y,z,c,u,v) for x,y,z in p]);faces.extend([[offset,offset+i,offset+i+1] for i in range(1,len(p)-1)]);roles.extend([materials.index(role)]*(len(p)-2))
    for i,(x0,x1) in enumerate(zip(xs,xs[1:])):
        for k,(y0,y1) in enumerate(zip(ys,ys[1:])):
            x=(x0+x1)/2;y=(y0+y1)/2;asphalt=abs(y)<ax+1e-8 or (abs(x)<by+1e-8 and (not branch or y*branch>0))
            z=c[2]+(0 if asphalt else .15);cells[i,k]=z
            face([(x0,y0,z),(x1,y0,z),(x1,y1,z),(x0,y1,z)],'asphalt' if asphalt else 'sidewalk')
            face([(x0,y1,c[2]-.3),(x1,y1,c[2]-.3),(x1,y0,c[2]-.3),(x0,y0,c[2]-.3)],'retaining')
    # Only height discontinuities receive risers; gates remain open to roads.
    for (i,k),z in cells.items():
        x0,x1=xs[i:i+2];y0,y1=ys[k:k+2]
        for neighbor,p,q in (((i+1,k),(x1,y0),(x1,y1)),((i,k+1),(x1,y1),(x0,y1)),((i-1,k),(x0,y1),(x0,y0)),((i,k-1),(x0,y0),(x1,y0))):
            lower=cells.get(neighbor,z)
            if neighbor not in cells and branch and ((branch==1 and k==0 and neighbor==(i,k-1)) or (branch==-1 and k==len(ys)-2 and neighbor==(i,k+1))):lower=c[2]-.3
            if z>lower+1e-8:face([(*p,lower),(*q,lower),(*q,z),(*p,z)],'curb')
    return {'kind':'ENV_MESH','vertices':vertices,'faces':faces,'materials':materials,'face_materials':roles}
