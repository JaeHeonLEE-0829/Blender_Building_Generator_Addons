"""Derived, deterministic river cross sections. No ground sampling or Blender.

Each confluence owns one hub. Edge ribbons stop at its ports; they never
overlap independent surfaces at a junction. The four rings are bed, waterline,
wet shore and the finite terrain boundary. Levels remain authored node values.
"""
import math

from building_creator.core.regions import area, cross, validate_polygon
from building_creator.core.water_network import FIELDS, route


def radii(edge):
    half=edge['width']/2
    return (.65*half,half,half+edge['wet_width'],half+edge['wet_width']+edge['bank_width'])


def _unit(a,b):
    length=math.dist(a[:2],b[:2])
    if length<.05:raise ValueError('수계 구간의 평면 길이는 5cm 이상이어야 합니다.')
    return ((b[0]-a[0])/length,(b[1]-a[1])/length)


def _section(position,normal,edge,depth):
    return [[[position[0]+sign*radius*normal[0],position[1]+sign*radius*normal[1]] for sign in (1,-1)] for radius in radii(edge)],position[2],depth


def _surface(record,identity,rings,levels,depths,*,hub=False):
    """Loft shared indexed rings; closed hubs use one ring per radial layer."""
    vertices=[];burial=[];outer=[];faces=[];roles=[];water_vertices=[];water_faces=[];water_uv=[]
    def point(p,layer,z,depth):
        idx=len(vertices);vertices.append([*p,z-depth if layer==0 else z if layer==1 else z+.08]);burial.append(.02 if layer<2 else .01 if layer==2 else 0.)
        if layer==3:outer.append(idx)
        return idx
    def face(ids,role):
        for i in range(1,len(ids)-1):
            triangle=[ids[0],ids[i],ids[i+1]]
            if abs(cross(*(vertices[k] for k in triangle)))<1e-12:continue
            if cross(*(vertices[k] for k in triangle))<0:triangle.reverse()
            faces.append(triangle);roles.append(role)
    if hub:
        count=len(rings[0]);indices=[[point(p,layer,levels[0],depths[0]) for p in ring] for layer,ring in enumerate(rings)]
        for i in range(1,count-1):face([indices[0][0],indices[0][i],indices[0][i+1]],'river_bed')
        for layer in range(3):
            for i in range(count):
                j=(i+1)%count
                face([indices[layer][i],indices[layer+1][i],indices[layer+1][j],indices[layer][j]],'river_bed' if layer==0 else 'river_wet' if layer==1 else 'river_bank')
        water_vertices=[[*p,levels[0]] for p in rings[1]]
        water_uv=[list(p) for p in rings[1]]
        water_faces=[[0,i,i+1] for i in range(1,count-1)]
        outline=rings[3]
    else:
        indices=[[[point(p,layer,z,depth) for p in ring] for layer,ring in enumerate(section)] for section,z,depth in zip(rings,levels,depths)]
        for i in range(len(indices)-1):
            a,b=indices[i:i+2]
            face([a[0][0],a[0][1],b[0][1],b[0][0]],'river_bed')
            for layer in range(3):
                for side in (0,1):face([a[layer][side],b[layer][side],b[layer+1][side],a[layer+1][side]],'river_bed' if layer==0 else 'river_wet' if layer==1 else 'river_bank')
        water_vertices=[[*p,z] for section,z in zip(rings,levels) for p in section[1]]
        along=0.;previous=None
        for section,z in zip(rings,levels):
            center=[sum(p[k] for p in section[1])/2 for k in (0,1)]+[z]
            if previous is not None:along+=math.dist(previous,center)
            half=math.dist(*section[1])/2;water_uv.extend([[along,half],[along,-half]]);previous=center
        for i in range(len(rings)-1):
            k=2*i;water_faces.extend([[k,k+1,k+3],[k,k+3,k+2]])
        outline=[s[3][0] for s in rings]+[s[3][1] for s in reversed(rings)]
    # Public polygon validation is deliberately retained: sharp reversals or
    # miter overlaps are blocked instead of hiding folded faces in a render.
    validate_polygon(outline,max_points=256)
    if any(abs(cross(*(vertices[k] for k in f)))<1e-12 for f in faces):raise ValueError('퇴화한 하상·강변 단면입니다: '+identity)
    for f in water_faces:
        if cross(*(water_vertices[k] for k in f))<0:f.reverse()
    return {'identity':identity,**{k:record[k] for k in FIELDS},'vertices':vertices,'faces':faces,'roles':roles,'outer_indices':outer,'burial':burial,
            'water_vertices':water_vertices,'water_faces':water_faces,'water_uv':water_uv,'outline':outline,'flow_speed':record.get('flow_speed',0.)}


def layout(data):
    """Finite hub/ribbon partition, independent of map insertion order.

    Supported junction rays are at least30 degrees apart. A DROP is an explicit
    short spillway (10cm horizontal run), not a silently sloping normal edge.
    """
    nodes=data.get('water_nodes',{});edges=data.get('water_edges',{});ports={nid:[] for nid in nodes};depths={nid:0. for nid in nodes}
    for eid,e in sorted(edges.items()):
        path=route(data,e)
        for nid,a,b in ((e['source_id'],path[0],path[1]),(e['target_id'],path[-1],path[-2])):
            direction=_unit(a,b);ports[nid].append({'edge_id':eid,'direction':direction,'angle':math.atan2(direction[1],direction[0]),'radii':radii(e)})
            depths[nid]=max(depths[nid],e['depth'])
    result={};end_sections={};trims={}
    for nid,node in sorted(nodes.items()):
        members=sorted(ports[nid],key=lambda p:(p['angle'],p['edge_id']))
        if not members:continue
        z=node['position'][2];depth=depths[nid];center=node['position'][:2]
        if len(members)==1:
            p=members[0];u=p['direction'];normal=(-u[1],u[0]);end_sections[(nid,p['edge_id'])]=_section(node['position'],normal,edges[p['edge_id']],depth);trims[(nid,p['edge_id'])]=0.
            # Closed semicircular source/outlet. The final straight edge is
            # the same cross section used by the incident ribbon.
            rings=[[[center[0]+r*(math.cos(t)*normal[0]-math.sin(t)*u[0]),center[1]+r*(math.cos(t)*normal[1]-math.sin(t)*u[1])] for t in [i*math.pi/8 for i in range(9)]] for r in p['radii']]
        else:
            gaps=[(members[(i+1)%len(members)]['angle']-p['angle'])%math.tau for i,p in enumerate(members)];angle=min(gaps)
            if angle<math.pi/6-1e-9:raise ValueError('합류·연결 각도는30도 이상이어야 합니다: '+nid)
            straight=len(members)==2 and abs(angle-math.pi)<1e-9 and members[0]['radii']==members[1]['radii']
            distance=0. if straight else max(p['radii'][-1] for p in members)*(1/math.tan(angle/2)+.1)
            rings=[[] for _ in range(4)]
            for p in members:
                u=p['direction'];normal=(-u[1],u[0]);pos=[center[0]+distance*u[0],center[1]+distance*u[1],z]
                section=_section(pos,normal,edges[p['edge_id']],depth);end_sections[(nid,p['edge_id'])]=section;trims[(nid,p['edge_id'])]=distance
                for layer,r in enumerate(p['radii']):rings[layer].extend([[pos[0]-r*normal[0],pos[1]-r*normal[1]],[pos[0]+r*normal[0],pos[1]+r*normal[1]]])
            if straight:continue
            # Two incoming branches can occupy the same half-plane while the
            # downstream is still being authored. Their port hull alone ends
            # BEFORE the authoritative node. Close that exposed sector with
            # a concentric arc, retaining every original port cross-section.
            # A common maximum radius keeps unequal-width arc joins convex.
            needs_center=any(any(cross(ring[i-1],ring[i],center)<-1e-10 for i in range(len(ring))) for ring in rings)
            if needs_center:
                expanded=[[] for _ in rings]
                for i,p in enumerate(members):
                    for layer,ring in enumerate(rings):expanded[layer].extend(ring[2*i:2*i+2])
                    if gaps[i]<=math.pi:continue
                    start=p['angle']+math.pi/2;span=gaps[i]-math.pi;steps=max(1,math.ceil(span/(math.pi/8)))
                    for layer in range(4):
                        radius=max(member['radii'][layer] for member in members)
                        expanded[layer].extend([[center[0]+radius*math.cos(start+span*j/steps),center[1]+radius*math.sin(start+span*j/steps)] for j in range(steps+1)])
                rings=expanded
            # Every port must stay on the boundary of every layer. A convex
            # hull that discarded a narrow port would disconnect that edge.
            for ring in rings:
                if area(ring)<=0 or any(cross(ring[i-1],ring[i],ring[(i+1)%len(ring)])<-1e-8 for i in range(len(ring))):raise ValueError('폭 차이·접근 각도 때문에 합류 단면을 안전하게 연결할 수 없습니다: '+nid)
        item=_surface(node,nid,rings,[z],[depth],hub=True);item['edge_ids']=sorted(p['edge_id'] for p in members)
        downstream=next((p for p in members if edges[p['edge_id']]['source_id']==nid),members[0]);u=downstream['direction']
        if edges[downstream['edge_id']]['target_id']==nid:u=(-u[0],-u[1])
        item['water_uv']=[[sum((p[k]-center[k])*u[k] for k in (0,1)),-(p[0]-center[0])*u[1]+(p[1]-center[1])*u[0]] for p in rings[1]]
        item['flow_speed']=edges[downstream['edge_id']]['flow_speed'];result['water-node:'+nid]=item
    for eid,e in sorted(edges.items()):
        path=route(data,e);a=end_sections[(e['source_id'],eid)];b=end_sections[(e['target_id'],eid)]
        first,last=trims[(e['source_id'],eid)],trims[(e['target_id'],eid)]
        if len(path)==2:
            if math.dist(path[0][:2],path[-1][:2])-first-last<.05:raise ValueError('합류 접근 영역이 겹치거나 수계 구간이 너무 짧습니다: '+eid)
        elif math.dist(path[0][:2],path[1][:2])-first<.05 or math.dist(path[-2][:2],path[-1][:2])-last<.05:raise ValueError('제어점과 합류 접근 영역이 겹칩니다: '+eid)
        sections=[a]
        for i,pos in enumerate(path[1:-1],1):
            u,v=_unit(path[i-1],pos),_unit(pos,path[i+1]);norm=(-u[1]-v[1],u[0]+v[0]);length=math.hypot(*norm)
            if length<1e-9:raise ValueError('되접히는 수계 제어점입니다: '+eid)
            normal=(norm[0]/length,norm[1]/length);projection=normal[0]*(-u[1])+normal[1]*u[0]
            if projection<.25:raise ValueError('수계 꺾임의 마이터 길이가 지원 범위를 넘습니다: '+eid)
            sections.append(_section(pos,(normal[0]/projection,normal[1]/projection),e,e['depth']))
        # Target section was built with the outward ray, opposite edge flow.
        b=([list(reversed(pair)) for pair in b[0]],b[1],b[2])
        if e['kind']=='DROP':
            u=_unit(path[0],path[-1]);normal=(-u[1],u[0]);start=[sum(p[i] for p in a[0][1])/2 for i in (0,1)];end=[sum(p[i] for p in b[0][1])/2 for i in (0,1)];length=math.dist(start,end);run=min(.1,length/3)
            for s,z,depth in ((length/2-run/2,a[1],a[2]),(length/2+run/2,b[1],b[2])):sections.append(_section([start[0]+u[0]*s,start[1]+u[1]*s,z],normal,e,depth))
        sections.append(b)
        item=_surface(e,eid,[s[0] for s in sections],[s[1] for s in sections],[s[2] for s in sections]);item['node_ids']=[e['source_id'],e['target_id']];item['drop']=e['kind']=='DROP'
        result['water-edge:'+eid]=item
    return result
