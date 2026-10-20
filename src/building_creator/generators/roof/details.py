"""Editable rooftop modules built from portable meshes and material roles."""
import math
from building_creator.generators.geometry import box,tube,combine


def geometry(parameters):
    kind=parameters['roof_detail_kind']
    if kind=='WALKWAY':
        angle=parameters.get('angle',0); parts=[]
        for x,y,z in parameters['tiles']:
            part=box((.5,.65,.045),material='paver')
            part['vertices']=[[x+a*math.cos(angle)-b*math.sin(angle),
                               y+a*math.sin(angle)+b*math.cos(angle),z+c] for a,b,c in part['vertices']]
            parts.append(part)
    else:
        w,d,h=parameters['dimensions']
        parts=[box((w,d,.12),(0,0,.06),'planter')]
        for (sx,sy),drop in zip(((-1,-1),(1,-1),(1,1),(-1,1)),parameters.get('support_drops',[.12]*4)):
            parts.append(box((.16,.16,drop),(sx*(w/2-.08),sy*(d/2-.08),-drop/2),'structure'))
        if kind=='ACCESS':
            parts.extend([box((w-.18,d-.18,h-.12),(0,0,(h+.12)/2),'wall'),
                          box((w+.08,d+.08,.14),(0,0,h+.05),'roof'),
                          box((.92,.06,1.95),(-.25,-d/2+.055,1.1),'door'),
                          box((.12,.035,.06),(.08,-d/2+.012,1.08),'metal'),
                          box((1.12,.5,.1),(-.25,-d/2-.15,2.18),'accent'),
                          box((.55,.05,.3),(.85,-d/2+.04,1.85),'frame')])
        elif kind=='TANK':
            parts.append(tube([[0,0,.25],[0,0,h-.25]],.68,'tank',sides=16))
            for z in (.3,h*.45,h-.3):
                # Three slim collars break up the tank silhouette.
                parts.append(tube([[0,0,z-.025],[0,0,z+.025]],.7,'metal',sides=16))
            parts.append(tube([[0,0,h-.25],[0,0,h-.12]],.4,'metal',sides=12))
            parts.append(tube([[.58,0,.5],[.78,0,.5],[.78,0,.16]],.06,'metal'))
        elif kind=='HVAC':
            parts.append(box((w-.25,d-.25,h-.15),(0,0,(h+.15)/2),'equipment'))
            for x in (-.42,.42):
                parts.append(tube([[x,0,h],[x,0,h+.025]],.28,'frame',sides=12))
                parts.append(tube([[x,0,h+.025],[x,0,h+.04]],.095,'metal',sides=8))
            for z in (.35,.5,.65,.8):
                parts.append(box((w-.45,.03,.04),(0,-d/2+.11,z),'frame'))
            if parameters.get('screen'):
                for x in (-w/2+.04,w/2-.04):
                    for z in (.3,.5,.7,.9,1.1):
                        parts.append(box((.055,d-.1,.1),(x,0,z),'accent'))
        else:
            raise ValueError('Unknown roof detail kind')
    result=combine(parts)
    result['evidence']={'roof_detail_version':1,'kind':kind}
    return result
