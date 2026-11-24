"""Administrative boundary annotations; no effects on terrain or scatter."""
import math
from building_creator.core.regions import polygon,area

def geometry(region,ground,sites,roads,strokes):
    from building_creator.generators.environment import constrained_height
    p=polygon(region);vertices=[];faces=[]
    source=ground.get('template',ground)
    def height(x,y):
        if source['kind']=='TERRAIN':return constrained_height(source,x,y,sites,roads,strokes)+.12
        if source['kind']=='MESH':
            from building_creator.core.ground_surface import mesh_height
            from building_creator.generators.terrain_application import height as applied
            return applied(source,x,y,mesh_height(source['mesh'],x,y))+.12
        return .12
    for a,b in zip(p,p[1:]+p[:1]):
        # Offset to the inside: the annotation itself never exceeds the polygon.
        length=math.dist(a,b);sign=1 if area(p)>0 else -1
        nx,ny=-(b[1]-a[1])/length*.06*sign,(b[0]-a[0])/length*.06*sign
        i=len(vertices);za,zb=height(*a),height(*b)
        vertices.extend([[*a,za],[*b,zb],[b[0]+nx,b[1]+ny,zb],[a[0]+nx,a[1]+ny,za]])
        faces.append([i,i+1,i+2,i+3])
    return {'kind':'ENV_MESH','region_annotation':True,'vertices':vertices,'faces':faces,'materials':['marking'],'face_materials':[0]*len(faces),'polygon':p,'point_ids':region['point_ids']}
