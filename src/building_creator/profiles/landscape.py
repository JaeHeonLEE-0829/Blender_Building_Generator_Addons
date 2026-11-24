"""Shared landscaping for legacy and architectural kit envelopes."""
import math
from building_creator.core.values import seed_for

def assemble_landscape(doc,components,polygon,footprint,add,protected):
    p=doc['parameters']; seed=p['building.seed']
    from building_creator.generators.vegetation.placement import scatter
    from building_creator.generators.vegetation.urban import validate_style
    from building_creator.core.semantic.spatial import clearance_bounds
    from building_creator.generators.vegetation.controls import validate,kind as plant_kind,dimensions,DEFAULTS
    validate(p)
    if any(k in p for k in DEFAULTS):p.setdefault('vegetation.controls_version',1)
    style=validate_style(p)
    urban=style in ('URBAN','PAINTERLY')
    plant_scale=p.get('vegetation.scale',1.)
    variation=p.get('vegetation.variation',.18)
    max_scale=plant_scale*(1+variation)
    wind_margin=p.get('vegetation.wind',0.) if style=='PAINTERLY' else 0.
    kinds=[p.get('vegetation.kind','MIXED')] if p.get('vegetation.kind','MIXED')!='MIXED' else ['TREE','SHRUB','GRASS']
    width_factor=max(dimensions(p,k)[0] for k in kinds)
    height_factor=max(dimensions(p,k)[1] for k in kinds)
    radius=(max(1.2 if p.get('vegetation.planters',True) else 0,1.65*width_factor)+wind_margin)*max_scale if urban else .55
    plant_seed=seed_for(seed,'vegetation')
    if p.get('vegetation.seed',0):plant_seed=seed_for(plant_seed,p['vegetation.seed'])
    clearances=[]
    for host in components.values():
        for clearance in host['clearances']:
            low,high=clearance_bounds(host,clearance)
            extra=p.get('vegetation.entrance_space',0.) if clearance['purpose']=='ACCESS' else 0.
            clearances.append(([v-extra if i<2 else v for i,v in enumerate(low)],
                               [v+extra if i<2 else v for i,v in enumerate(high)]))
    placement=scatter(polygon,int(p.get('vegetation.count',0)),seed=plant_seed,
        surfaces=p.get('vegetation.surfaces',()),
        clearances=clearances,
        spacing=max(p.get('vegetation.spacing',1.2),radius*2+.2) if urban else p.get('vegetation.spacing',1.2),
        radius=radius,height=(4.4*height_factor+max(0,p.get('vegetation.planter_height',.38)-.38))*max_scale if urban else 2.45,
        setback=p.get('vegetation.setback',1.2),pattern=p.get('vegetation.layout','SCATTER'),side=p.get('vegetation.side','ALL'),
        band_width=p.get('vegetation.band_width',2.),instance_budget=p.get('vegetation.budget',25000))
    for rank,(index,position,surface) in enumerate(zip(placement['candidate_indices'],placement['positions'],placement['surface_ids'])):
        kind=plant_kind(p,rank,index,plant_seed) if urban else 'TREE'
        cid=add(f'vegetation.{index}','VEGETATION','VEGETATION.'+kind,'VEGETATION',footprint,position,
                params={'placement_surface':surface,**({'style':style,'plant_kind':kind,'variant':0,
                        'quality':p.get('vegetation.quality','STANDARD'),
                        **{k.removeprefix('vegetation.'):p[k] for k in DEFAULTS if k in p and k.rsplit('.',1)[-1] in ('tree_height','tree_width','shrub_scale','grass_scale','planter_height')},
                        **({'planters':p['vegetation.planters']} if 'vegetation.planters' in p else {}),
                        **({'density':p.get('vegetation.density',1.),'wind':p.get('vegetation.wind',0.),
                            'planters':p.get('vegetation.planters',True)}
                           if style=='PAINTERLY' else {})} if urban else {})})
        if urban and not protected(cid,'VEGETATION'):
            local_seed=components[cid]['seed']
            if p.get('vegetation.seed',0):
                local_seed=seed_for(local_seed,p['vegetation.seed'])
                components[cid]['seed']=local_seed
            components[cid]['parameters']['variant']=seed_for(local_seed,'variant')%3
            factor=plant_scale*(1+variation*(2*(seed_for(local_seed,'size')/2**64)-1))
            angle=(seed_for(local_seed,'turn')%4)*math.pi/2
            components[cid]['transform']['scale']=[factor]*3
            components[cid]['transform']['rotation_quaternion']=[math.cos(angle/2),0,0,math.sin(angle/2)]
    doc['extensions']['org.buildingcreator.authoring']['vegetation_placement']={
        'metrics':placement['metrics'],'warnings':placement['warnings']}
