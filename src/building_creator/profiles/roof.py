"""Fit rooftop service structures into the actual, possibly concave roof."""
import math

from building_creator.generators.vegetation.placement import _inside,_distance


def layout(polygon,parameters,*,reserved=()):
    design=parameters.get('roof.design','MINIMAL')
    if design not in ('MINIMAL','RESIDENTIAL','SERVICE'):
        raise ValueError('Unknown rooftop design')
    count=parameters.get('roof.equipment_count',3)
    if type(count) is not int or not 0<=count<=12:
        raise ValueError('Roof equipment count must be between 0 and 12')
    result={'version':1,'design':design,'items':[],'omitted':[],'reason':''}
    if design=='MINIMAL':
        return result
    if parameters.get('roof.slope',0):
        result['reason']='PITCHED_ROOF'
        return result
    taper=parameters.get('massing.taper',0)
    scale=max(.2,1-taper)
    polygon=[[x*scale,y*scale] for x,y in polygon]
    angle=math.atan2(polygon[1][1]-polygon[0][1],polygon[1][0]-polygon[0][0])
    def local(point):
        x,y=point[:2]
        return [x*math.cos(angle)+y*math.sin(angle),-x*math.sin(angle)+y*math.cos(angle)]
    def world(point):
        x,y=point
        return [x*math.cos(angle)-y*math.sin(angle),x*math.sin(angle)+y*math.cos(angle)]
    boundary=[local(p) for p in polygon]
    edges=list(zip(boundary,boundary[1:]+boundary[:1]))
    low=[min(p[i] for p in boundary) for i in (0,1)]
    high=[max(p[i] for p in boundary) for i in (0,1)]
    occupied=[]
    for points in reserved:
        points=[local(p) for p in points]
        occupied.append([min(p[0] for p in points),min(p[1] for p in points),
                         max(p[0] for p in points),max(p[1] for p in points)])
    specs=[]
    if parameters.get('roof.access',True):
        specs.append(('access','ACCESS',3.1,2.6,2.6))
    if parameters.get('roof.tank',True):
        specs.append(('tank','TANK',1.8,1.8,2.1))
    for i in range(count):
        specs.append((f'equipment.{i}','HVAC',2.0,1.35,1.05))
    # Stable, bounded candidates; center/back first leaves the front riser corridor clear.
    candidates=[(.5,.64),(.78,.7),(.24,.68),(.76,.37),(.25,.38)]
    candidates.extend((x/10,y/10) for y in range(9,0,-1) for x in range(1,10))
    def fits(x,y,w,d):
        corners=[[x-w/2,y-d/2],[x+w/2,y-d/2],[x+w/2,y+d/2],[x-w/2,y+d/2]]
        if not all(_inside(p,boundary) and min(_distance(p,a,b) for a,b in edges)>.35 for p in corners):
            return False
        # Reject a re-entrant polygon edge even when all rectangle corners are inside.
        if any(x-w/2<=p[0]<=x+w/2 and y-d/2<=p[1]<=y+d/2 for p in boundary):
            return False
        return not any(x+w/2+.45>r[0] and x-w/2-.45<r[2] and
                       y+d/2+.45>r[1] and y-d/2-.45<r[3] for r in occupied)
    minimum=min(x+y for x,y in polygon)
    def surface(point):
        return .18*scale+(sum(point)-minimum)*math.tan(math.radians(1))
    for slot,kind,w,d,h in specs:
        for u,v in candidates:
            x,y=low[0]+u*(high[0]-low[0]),low[1]+v*(high[1]-low[1])
            if not fits(x,y,w,d):
                continue
            center=world([x,y])
            corners=[world([x+dx*w/2,y+dy*d/2]) for dx,dy in ((-1,-1),(1,-1),(1,1),(-1,1))]
            elevations=[surface(p) for p in corners]
            rise=max(elevations)+.12
            result['items'].append({'slot':slot,'kind':kind,'xy':[v/scale for v in center],
                'angle':angle,'rise':rise,'dimensions':[w,d,h],
                'support_drops':[rise-z for z in elevations],
                'screen':bool(parameters.get('roof.screens',design=='SERVICE'))})
            occupied.append([x-w/2,y-d/2,x+w/2,y+d/2])
            break
        else:
            result['omitted'].append(slot)
    # Narrow inspection pavers are a separate editable component, with individual surface heights.
    if parameters.get('roof.walkway',True):
        tiles=[]
        y=low[1]+1.35
        for i in range(min(120,max(0,int((high[0]-low[0]-1.2)/.65)))):
            x=low[0]+.65+i*.65
            if fits(x,y,.5,.65):
                point=world([x,y])
                tiles.append([point[0]/scale,point[1]/scale,surface(point)+.04])
        if tiles:
            result['items'].append({'slot':'walkway','kind':'WALKWAY','tiles':tiles,'angle':angle,'rise':0,'xy':[0,0]})
    return result
