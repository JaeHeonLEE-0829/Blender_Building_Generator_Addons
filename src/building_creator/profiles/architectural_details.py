"""V2 occupancy/style assembly decisions; fixed-section parts have stable slots.

These are art-directed modular interpretations, not reproductions of a specific
building. All placements use the same facade basis and available bay clearance.
"""
from building_creator.core.values import seed_for


def ground_use(parameters):
    choice=parameters.get('architecture.ground_use','AUTO')
    if choice not in ('AUTO','RESIDENTIAL','LOBBY','SHOP'):
        raise ValueError('Choose residential, lobby or shop ground-floor use.')
    return {'HOUSE':'RESIDENTIAL','APARTMENT':'LOBBY','CUSTOM':'SHOP'}.get(
        parameters['building.type'],'RESIDENTIAL') if choice=='AUTO' else choice


def facade(add,block,slot,wall,position,angle,edge,floor,height,parameters,style):
    if not parameters.get('architecture.facade_detail',True):return
    w=edge['length'];family=style['key']
    if parameters.get('architecture.services',True) and w>2:
        # Inside the reserved corner zone, outside all opening envelopes.
        u=w/2-.23
        add(slot+'.drain','MEP_ROUTE','MEP.RAINWATER','MEP',wall,position(u,height/2,.075),angle,
            {'kit_kind':'DRAIN','height_m':height,'radius_m':.045})
    if family=='TOKYO_SHOWA':
        block(slot+'.sill-course','FACADE.TIMBER.COURSE',wall,position(0,.32,.045),
              (max(.1,w-.3),.09,.16),angle,'frame')
    elif family=='SEOUL_LOWRISE':
        block(slot+'.brick-course','FACADE.BRICK.COURSE',wall,position(0,height-.32,.045),
              (max(.1,w-.3),.09,.09),angle,'frame')
    elif family=='CIVIC_BRUTALIST':
        for i,u in enumerate((-w/2+.35,w/2-.35)):
            if w>2:
                block(slot+f'.corbel.{i}','FACADE.CORBEL',wall,position(u,height-.48,.22),
                      (.28,.44,.5),angle,'slab')


def opening(add,block,slot,host,position,angle,u,v,w,h,pitch,floor,eid,parameters,style,is_door,is_shop):
    if not parameters.get('architecture.facade_detail',True):return
    family=style['key'];home=ground_use(parameters)=='RESIDENTIAL'
    def module(suffix,kind,semantic,pos,**values):
        return add(slot+'.detail.'+suffix,'EXTERIOR_STRUCTURE',semantic,'EXTERIOR',host,pos,angle,
                   {'kit_kind':kind,**values})
    if is_door:
        if home:
            module('threshold','BOX','EXTERIOR.ENTRY.STEP',position(u,.015,.32),
                   dimensions=[w+.22,.64,.07],material='foundation')
            block(slot+'.nameplate','EXTERIOR.ENTRY.NAMEPLATE',host,
                  position(u+w/2+.12,1.55,.025),(.12,.05,.2),angle,'metal')
        elif ground_use(parameters)=='LOBBY':
            module('portal','PORTAL','EXTERIOR.ENTRY.PORTAL',position(u,h/2,.1),width_m=w+.18,height_m=h+.18)
        return
    if is_shop:
        module('shop-transom','LOUVRE','EXTERIOR.SHOP.TRANSOM',position(u,v+h/2-.18,.03),
               width_m=w-.14,height_m=.28,depth_m=.065,vertical=True,material='frame')
        return
    # Repetition aligns to a bay. The seeded accent decision is whole-module only.
    variation=parameters.get('architecture.detail_variation',.35)
    if not isinstance(variation,(int,float)) or not 0<=variation<=1:
        raise ValueError('Facade variation must be between 0 and 1.')
    accent=seed_for(parameters['building.seed'],eid,slot,'detail')%1000<variation*1000
    block(slot+'.sill','EXTERIOR.WINDOW.SILL',host,position(u,v-h/2-.055,.11),
          (min(pitch-.14,w+.16),.3,.11),angle,'frame' if family=='TOKYO_SHOWA' else 'slab')
    if family=='TOKYO_SHOWA':
        shutter=min(.42,(pitch-w)/2-.12)
        if shutter>=.18:
            for side in (-1,1):
                module('shutter'+str(side),'LOUVRE','EXTERIOR.TIMBER.SHUTTER',
                       position(u+side*(w/2+shutter/2+.05),v,.04),width_m=shutter,
                       height_m=h,depth_m=.09,vertical=True,material='frame')
        if floor>1 and accent:
            module('guard','BALCONY','EXTERIOR.WINDOW.GUARD',position(u,v-h/2,.025),
                   width_m=w,depth_m=.18,rail_height_m=.5,deck=False,returns=True,solid=False)
    elif family=='SEOUL_LOWRISE':
        if floor>1 and accent and parameters.get('architecture.services',True):
            module('ac','AC_UNIT','MEP.AIRCONDITIONER',position(u,v-h/2-.31,.24),width_m=.64)
    elif family=='CIVIC_BRUTALIST':
        module('sunshade','LOUVRE','EXTERIOR.CONCRETE.SUNSHADE',position(u,v+h/2-.22,.23),
               width_m=w-.2,height_m=.34,depth_m=.46,vertical=False,material='slab')
