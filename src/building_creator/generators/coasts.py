"""Coastal water/foam mesh kernel, pending Environment/public UI integration."""
import math
from building_creator.core.coasts import validate,coordinates


def geometry(record,bounds,expression):
    """Clip the actual water domain at the shore; retain metre-space UVs.

    This is not a flat rectangle tagged as a sea. The clipped shallow/offshore
    surface and separate finite foam strips have their real local boundaries.
    Native Scene Time displacement is integrated by the adapter later.
    """
    validate(record,bounds)
    if expression not in ('ANIME','REALISTIC'):raise ValueError('지원 해안 표현을 명시하세요.')
    cell=2. if expression=='ANIME' else 1.
    nx=math.ceil((bounds[2]-bounds[0])/cell);ny=math.ceil((bounds[3]-bounds[1])/cell)
    if (nx+1)*(ny+1)>200000:raise ValueError('개발 해안 메시 범위를 세분 구역으로 나누세요.')
    vertices=[];faces=[];roles=[];uv=[];lookup={}
    def clip(polygon,limit,keep_less):
        out=[]
        for a,b in zip(polygon,polygon[1:]+polygon[:1]):
            da=coordinates(record,*a)[0]-limit;db=coordinates(record,*b)[0]-limit
            ia=da<=0 if keep_less else da>=0;ib=db<=0 if keep_less else db>=0
            if ia:out.append(a)
            if ia!=ib:
                t=da/(da-db);out.append([a[i]+t*(b[i]-a[i]) for i in (0,1)])
        return out
    def polygon(points,role,offset=0.):
        if len(points)<3:return
        area=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1]))/2
        if abs(area)<1e-12:return
        if area<0:points=list(reversed(points))
        indices=[];coords=[]
        for p in points:
            key=(round(p[0],10),round(p[1],10),offset)
            if key not in lookup:lookup[key]=len(vertices);vertices.append([*key[:2],record['level']+offset])
            index=lookup[key]
            if not indices or index!=indices[-1]:indices.append(index);land,station=coordinates(record,*key[:2]);coords.append([-land,station])
        if len(indices)>1 and indices[0]==indices[-1]:indices.pop();coords.pop()
        for i in range(1,len(indices)-1):
            triangle=[indices[0],indices[i],indices[i+1]]
            a,b,c=[vertices[k] for k in triangle]
            if abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))<1e-12:continue
            faces.append(triangle);roles.append(role);uv.append([coords[0],coords[i],coords[i+1]])
    for ix in range(nx):
        x0=bounds[0]+(bounds[2]-bounds[0])*ix/nx;x1=bounds[0]+(bounds[2]-bounds[0])*(ix+1)/nx
        for iy in range(ny):
            y0=bounds[1]+(bounds[3]-bounds[1])*iy/ny;y1=bounds[1]+(bounds[3]-bounds[1])*(iy+1)/ny
            quad=[[x0,y0],[x1,y0],[x1,y1],[x0,y1]];sea=clip(quad,0.,True)
            polygon(clip(sea,-record['shallow_width'],False),'sea_shallow')
            polygon(clip(sea,-record['shallow_width'],True),'sea_deep')
            for start,end in ((.15,.7),(2.2,2.8),(5.1,5.55)):
                band=clip(clip(sea,-start,True),-end,False)
                polygon(band,'sea_foam',.004)
    materials=['sea_shallow','sea_deep','sea_foam']
    return {'kind':'ENV_MESH','vertices':vertices,'faces':faces,'materials':materials,
            'face_materials':[materials.index(r) for r in roles],
            'uv_maps':{'CoastCoord':uv},'smooth':expression=='REALISTIC'}
