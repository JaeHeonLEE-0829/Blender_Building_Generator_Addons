"""Fixed-section detail kit and watertight single-ridge polygon roof.

Roof cells are clipped to the footprint (including L/U voids). No intersecting
roof volumes or booleans are used. Decorative seams repeat at physical spacing.
"""
import math
from building_creator.generators.geometry import box,combine,tube


def geometry(p):
    kind=p['kit_kind'];parts=[]
    if kind=='DRAIN':
        h=p['height_m'];r=p['radius_m']
        parts.append(tube([(0,0,-h/2),(0,0,h/2)],r,'metal'))
        for z in (-h*.36,h*.36):parts.append(box((.13,.12,.045),(0,.015,z),'metal'))
    elif kind=='LOUVRE':
        w,h,d=p['width_m'],p['height_m'],p['depth_m'];mat=p.get('material','frame')
        for x in (-w/2+.025,w/2-.025):parts.append(box((.05,d,h),(x,0,0),mat))
        for z in (-h/2+.025,h/2-.025):parts.append(box((max(.03,w-.1),d,.05),(0,0,z),mat))
        vertical=p.get('vertical',False);extent=w if vertical else h
        count=max(1,math.floor((extent-.1)/.12))
        for i in range(count):
            offset=-extent/2+.05+(i+.5)*(extent-.1)/count
            parts.append(box((.035,d,h-.1) if vertical else (w-.1,d,.035),
                             (offset,0,0) if vertical else (0,0,offset),mat))
    elif kind=='PORTAL':
        w,h=p['width_m'],p['height_m']
        for x in (-w/2-.1,w/2+.1):parts.append(box((.2,.36,h),(x,0,0),'slab'))
        parts.append(box((w+.4,.5,.18),(0,-.07,h/2+.09),'slab'))
    elif kind=='AC_UNIT':
        w=p['width_m'];parts.append(box((w,.34,.4),(0,0,0),'metal'))
        for i in range(7):parts.append(box((w-.1,.025,.018),(0,-.182,-.15+i*.05),'frame'))
        for x in (-w*.35,w*.35):parts.append(box((.06,.46,.06),(x,.02,-.23),'metal'))
    elif kind=='PITCHED_CAP':return pitched_cap(p)
    else:raise ValueError('Unsupported detail module '+kind)
    return combine(parts)


def pitched_cap(p):
    from building_creator.generators.massing.tiers import difference_tiles
    from building_creator.generators.facade.kit_modules import weld_cells
    polygon=p['polygon'];low=min(v[1] for v in polygon);high=max(v[1] for v in polygon);mid=(low+high)/2
    slope=math.tan(math.radians(p['pitch_deg']))
    if not 10<=p['pitch_deg']<=45:raise ValueError('Roof pitch supports 10–45 degrees.')
    def height(y):return .15+max(0,min(y-low,high-y))*slope
    parts=[]
    for tile in difference_tiles(polygon):
        a,b=tile[0][0],tile[1][0];c,d=tile[0][1],tile[2][1]
        cuts=sorted({c,d,*([mid] if c<mid<d else [])})
        for y0,y1 in zip(cuts,cuts[1:]):
            corners=[(a,y0),(b,y0),(b,y1),(a,y1)]
            vertices=[[x,y,0] for x,y in corners]+[[x,y,height(y)] for x,y in corners]
            parts.append({'vertices':vertices,'faces':[[0,3,2,1],[4,5,6,7],[0,1,5,4],
                [1,2,6,5],[2,3,7,6],[3,0,4,7]],'materials':['roof','wall'],
                'face_materials':[0,0,1,1,1,1]})
    roof=weld_cells(combine(parts))
    if p.get('seams',True):
        seams=[]
        # Clip every seam to occupied cells, including notches and courtyard edges.
        for tile in difference_tiles(polygon):
            a,b=tile[0][0],tile[1][0];c,d=tile[0][1],tile[2][1]
            start=math.ceil((c-low)/.38)
            for i in range(start,math.ceil((d-low)/.38)):
                y=low+i*.38
                if c+1e-5<y<d-1e-5:
                    seams.append(tube([(a+.015,y,height(y)+.012),(b-.015,y,height(y)+.012)],.022,'roof',sides=4))
        roof=combine([roof,*seams])
    return roof
