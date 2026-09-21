"""Lightweight deterministic damage authoring; simulation remains an explicit command."""
import math
import random
from building_creator.generators.geometry import box,tube,combine


def damage_geometry(parameters,seed=0):
    state=parameters.get('failure_state','SURFACE').upper()
    aliases={'CRACKED':'CRACK','SPALLED':'SPALL','DAMAGED':'SPALL','COLLAPSED':'COLLAPSE'}
    state=aliases.get(state,state)
    if state not in ('SURFACE','CRACK','SPALL','BREACH','COLLAPSE'):
        raise ValueError('Unsupported damage failure state')
    width=parameters.get('width_m',1.); height=parameters.get('height_m',.5)
    severity=parameters.get('severity',.5)
    if not all(isinstance(v,(int,float)) and math.isfinite(v) for v in (width,height,severity)) or min(width,height)<=0 or not 0<=severity<=1:
        raise ValueError('Invalid damage dimensions or severity')
    rng=random.Random(seed); parts=[]
    if state=='SURFACE':
        parts.append(box((width,.006,height),material='damage'))
    elif state=='CRACK':
        for branch in range(1+int(severity*5)):
            points=[[(-.5+i/5)*width,-.015,math.sin(i+branch)*height*.15+rng.uniform(-.1,.1)*height] for i in range(6)]
            parts.append(tube(points,.002+.008*severity,'damage',sides=4))
    else:
        count=4+int(severity*16)
        for index in range(count):
            angle=index*math.tau/count
            x=math.cos(angle)*width*.4; z=math.sin(angle)*height*.4
            size=.06+rng.random()*.15
            if state=='COLLAPSE':
                x=rng.uniform(-width/2,width/2); z=-height/2+rng.random()*.12
            parts.append(box((size,.04+severity*.15,size),(x,-.03-rng.random()*.2,z),'damage'))
        if state=='SPALL':
            parts.append(box((width*.8,.01,height*.7),material='damage'))
    geometry=combine(parts)
    geometry['evidence']={'failure_state':state,'severity':severity,'simulation_built':False,
                          'authoring_layer':True,'structural_cut_requested':state in ('BREACH','COLLAPSE')}
    return geometry
