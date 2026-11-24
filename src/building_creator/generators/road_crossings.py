"""Paint over the connected junction, using the +X crossing kit convention."""
from building_creator.core.road_crossings import layout
from building_creator.core.road_junctions import basis,position

def geometry(d,j,value):
    item=layout(d,j,value);u,v=basis(d,j);vertices=[];faces=[];road_width=2*item['half'];band=item['band'];start=item['start'];normal=item['normal'];axis=item['axis']
    def box(x0,x1):
        local=[(x0,-band/2,.002),(x1,-band/2,.002),(x1,band/2,.002),(x0,band/2,.002),(x0,-band/2,.006),(x1,-band/2,.006),(x1,band/2,.006),(x0,band/2,.006)];offset=len(vertices)
        for x,y,z in local:
            p=[start[k]+x*normal[k]-y*axis[k] for k in (0,1)];vertices.append(position(*p,j['center'][2]+z,j['center'],u,v))
        faces.extend([[offset+n for n in f] for f in ((0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7))])
    # The asset progresses across the road. Stripe modules repeat only within
    # the explicit road width; no geometry is rescaled to make a candidate fit.
    count=max(1,int((road_width+.45)//.9));occupied=count*.45+(count-1)*.45;margin=(road_width-occupied)/2
    for index in range(count):
        x0=item['ramp']+margin+index*.9;box(x0,x0+.45)
    return {'kind':'ENV_MESH','vertices':vertices,'faces':faces,'materials':['crosswalk_white'],'face_materials':[0]*len(faces),'crossing_id':value['crossing_id'],'junction_id':value['junction_id'],'asset_binding':value['asset_binding']}
