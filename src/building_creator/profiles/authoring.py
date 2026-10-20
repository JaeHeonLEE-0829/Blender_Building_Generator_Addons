"""Built-in reference profiles compiled into editable, schema-compatible Blueprints."""
import math
from datetime import datetime, timezone
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.values import new_id, stable_id, seed_for, Transform
from building_creator.generators.site.footprint import archetype,setback
from building_creator.core.profile import resolve_profiles
from building_creator.generators.building import component_controls,control_dimensions,population_selected,preserve_population,massing_point


STAGES = ['SETUP','SITE','MASSING','FACADE','DOORS','OPENINGS','EXTERIOR','ROOF',
          'FIXTURES','MEP','MATERIALS','AGING','VEGETATION','LIGHTING','DESTRUCTION','FINISH']
DEPENDENCIES = {'SETUP':[], 'SITE':['SETUP'], 'MASSING':['SITE'], 'FACADE':['MASSING'],
                'DOORS':['FACADE'], 'OPENINGS':['DOORS'], 'EXTERIOR':['OPENINGS'],
                'ROOF':['MASSING'], 'FIXTURES':['ROOF','EXTERIOR'], 'MEP':['FIXTURES','OPENINGS'],
                'MATERIALS':['MEP'], 'AGING':['MATERIALS'], 'VEGETATION':['SITE','MEP'],
                'LIGHTING':['OPENINGS','FIXTURES'], 'DESTRUCTION':['AGING'],
                'FINISH':['DESTRUCTION','VEGETATION','LIGHTING']}
PROFILES = {
    'APARTMENT': {'floors':5,'height':2.8,'width':18.,'depth':10.,'bays':4,
                  'capabilities':['REPETITIVE_FACADE','BALCONY','EXTERNAL_MEP','ROOF_FLAT']},
    'HOUSE': {'floors':2,'height':2.9,'width':11.,'depth':8.,'bays':3,
              'capabilities':['ROOF_PITCHED','PORCH']},
    'FACTORY': {'floors':1,'height':8.,'width':30.,'depth':18.,'bays':5,
                'capabilities':['ROOF_FLAT','LOADING_DOCK','INDUSTRIAL_MEP']},
    'TRADITIONAL': {'floors':1,'height':3.,'width':12.,'depth':8.,'bays':4,
                    'capabilities':['ROOF_PITCHED','PORCH']},
    'CUSTOM': {'floors':3,'height':3.,'width':12.,'depth':10.,'bays':4,'capabilities':['ROOF_FLAT']},
}


def default_parameters(profile='APARTMENT', *, seed=1):
    """Return bounded built-in defaults without compiling geometry.

    UI reset actions use the same authoritative defaults as new Blueprint creation.
    """
    if profile not in PROFILES:
        raise ValueError('Unknown built-in profile')
    defaults=PROFILES[profile]
    p={'building.type':profile,'building.archetype':'RECTANGLE','building.seed':seed,
       'building.floor_count':defaults['floors'],'building.floor_height':defaults['height'],
       'site.width':defaults['width'],'site.depth':defaults['depth'],'facade.bays':defaults['bays'],
       'roof.slope':32 if 'ROOF_PITCHED' in defaults['capabilities'] else 0,
       'balcony.enabled':profile=='APARTMENT','vegetation.count':8 if profile=='APARTMENT' else 4,'lighting.energy':80,
       'aging.strength':.15,'material.style':'HYBRID','material.color':[.62,.64,.67,1],
       'destruction.enabled':False,'authoring.mode':'AUTO','optimization.component_budget':5000,
       'optimization.allow_large_generation':False}
    p.update({'window.width':1.8,'window.height':1.5,'window.frame':.07,'window.mullions':1,
              'door.width':4 if profile=='FACTORY' else 1.8,'door.height':4.5 if profile=='FACTORY' else 2.2,
              'site.setback':0.,'site.orientation':0.,'massing.taper':0.,'massing.offset':0.,
              'massing.podium':False,'massing.mechanical':False,'massing.penthouse':False,
              'structure.columns_enabled':True,'structure.column_width':.12,'structure.column_inset':.2,
              'facade.linked':True,'facade.default_cell':'WINDOW',
              'entrance.facade':'front','entrance.bay':0,'entrance.canopy':False,'door.design':'PROFILE',
              'canopy.width':3.,'canopy.depth':1.5,'canopy.height':2.6,
              'roof.parapet':.6,'mep.radius':.06,'mep.support_spacing':1.5,
              'fixture.type':'VENT' if profile=='FACTORY' else 'AC',
              'material.mapping':'OBJECT','material.roughness':.65,'material.metallic':0.,
              'aging.kind':'DIRT','vegetation.spacing':1.2,'vegetation.setback':1.2,
              'lighting.window_glow':.25,'destruction.state':'SURFACE','destruction.severity':.5})
    p.update({'roof.design':'RESIDENTIAL' if profile=='APARTMENT' else 'MINIMAL',
              'vegetation.style':'URBAN' if profile=='APARTMENT' else 'CLASSIC',
              'vegetation.layout':'STREET' if profile=='APARTMENT' else 'SCATTER',
              'vegetation.palette':'CITY','vegetation.scale':1.,'vegetation.variation':.18,
              'vegetation.quality':'STANDARD'})
    if profile=='APARTMENT':
        p['material.roof_color']=[.23,.29,.31,1]
    p.update({'material.surface_version':2,'material.wall_texture':'PLASTER',
              'material.texture_width':.6,'material.texture_height':.24,
              'material.texture_grout':.012,'material.texture_contrast':.65,
              'material.texture_relief':.008,'material.texture_variation':.22})
    return p


def create_blueprint(profile='APARTMENT', *, building_id=None, seed=1, parameters=None, profile_layers=(),
                     rules=(), distributions=()):
    """Create reference authoring input with optional schema-shaped rule/distribution documents.

    Profile references are resolved against these explicit documents; no missing
    reference is discarded or implicitly downloaded/executed.
    """
    p=default_parameters(profile,seed=seed)
    defaults=PROFILES[profile]
    base_profile={'profile_id':stable_id('prof','builtin',profile),'version':'1.3.0','kind':'BUILDING_TYPE',
                  'priority':100,'enabled':True,'display_name':profile,'capabilities':defaults['capabilities'],
                  'parameters':p}
    layers=[base_profile,*profile_layers]
    resolved=resolve_profiles(layers,parameters=parameters or {})
    p=resolved.parameters
    bid=building_id or new_id('bldg')
    now=datetime.now(timezone.utc).isoformat()
    doc={'$schema':'building-creator://schema/blueprint/1.0','schema_version':'1.0.0',
         'building_id':bid,'revision':0,'generator':{'addon_version':'0.7.5','generator_api_version':1,
         'asset_schema_version':'1.0.0','plugin_sdk_version':'1.0.0'},
         'metadata':{'display_name':profile.title(),'created_at':now,'modified_at':now},
         'coordinate_system':{'unit':'METER','up_axis':'+Z','front_axis':'-Y','right_axis':'+X','handedness':'RIGHT_HANDED'},
         'profile_stack':[{'profile_id':v['profile_id'],'version':v['version'],'enabled':v['enabled'],'priority':v['priority']} for v in layers],
         'capabilities':list(resolved.capabilities),'stage_graph':{'nodes':{}},'parameters':p,
         'components':{},'rules':_documents(rules,'rule_id'),'distributions':_documents(distributions,'distribution_id'),
         'asset_bindings':{},'overrides':{},
         'extensions':{'org.buildingcreator.authoring':{'version':1,'profile':profile},
                       'org.buildingcreator.profiles':{'documents':layers}}}
    ids={s:stable_id('stg',bid,s) for s in STAGES}
    deps={k:list(v) for k,v in DEPENDENCIES.items()}
    if profile in ('HOUSE','TRADITIONAL'):
        deps['FACADE'].append('ROOF')
    for s in STAGES:
        inputs={'SITE':['site.','building.archetype'],'MASSING':['building.floor_count','building.floor_height','massing.'],
                'FACADE':['facade.'],'DOORS':['door.'],'OPENINGS':['window.'],'EXTERIOR':['balcony.'],
                'ROOF':['roof.'],'FIXTURES':['fixture.'],'MEP':['mep.'],'MATERIALS':['material.'],
                'AGING':['aging.'],'VEGETATION':['vegetation.'],'LIGHTING':['lighting.'],
                'DESTRUCTION':['destruction.'],'FINISH':['optimization.'],'SETUP':['building.seed']}
        doc['stage_graph']['nodes'][ids[s]]={'stage_id':ids[s],'stage_type':s,'state':'CONFIGURED',
            'depends_on':[ids[d] for d in deps[s]],'dependents':[ids[k] for k,v in deps.items() if s in v],
            'dirty_domains':[],'inputs':inputs[s],'outputs':[],'extensions':{}}
    return compile_blueprint(BuildingBlueprint(doc))


def compile_blueprint(blueprint):
    """Recompute auto slots; preserve explicit component overrides, locked stages and detach."""
    doc=blueprint.to_dict(); p=doc['parameters']
    if 'org.buildingcreator.authoring' not in doc.get('extensions',{}):
        return blueprint
    if p.get('authoring.mode') in ('MANUAL','EXACT'):
        return blueprint
    profiles=doc.get('extensions',{}).get('org.buildingcreator.profiles',{}).get('documents',[])
    disabled=set(); stage_configuration={}
    if profiles:
        resolved=resolve_profiles(profiles,stack=doc['profile_stack'],parameters=p,
                                  property_overrides={key:value['value'] for key,value in doc['overrides'].items()})
        p=resolved.parameters; doc['parameters']=p; doc['capabilities']=list(resolved.capabilities)
        stage_configuration={s['stage_type']:s for s in resolved.stage_configuration}
        disabled={s['stage_type'] for s in resolved.stage_configuration if not s.get('enabled',True)}
        if set(resolved.rule_refs)-set(doc['rules']) or set(resolved.distribution_refs)-set(doc['distributions']):
            raise ValueError('Profile references unresolved rules or distributions')
    for key,override in doc['overrides'].items():
        p[key]=override['value']
    from building_creator.profiles.architecture import resolve_style
    architecture_style=resolve_style(doc)
    bid=doc['building_id']; profile=p['building.type']; seed=p['building.seed']
    width,depth,floors,fh,bays=p['site.width'],p['site.depth'],p['building.floor_count'],p['building.floor_height'],p['facade.bays']
    if not 1<=floors<=200 or not 1<=bays<=100 or min(width,depth,fh)<=0:
        raise ValueError('Building dimensions outside supported positive budgets')
    if int(floors)!=floors or int(bays)!=bays:
        raise ValueError('Floor and bay counts must be integers')
    floors,bays=int(floors),int(bays)
    old=doc['components']; components={}; stage_by_type={s['stage_type']:s for s in doc['stage_graph']['nodes'].values()}
    for stage,configuration in stage_configuration.items():
        if stage not in stage_by_type:
            raise ValueError('Profile configures an unavailable stage: '+stage)
        stage_by_type[stage]['extensions']['org.buildingcreator.profile']=dict(configuration)
    def protected(cid,stage):
        c=old.get(cid)
        return c and (c['state']['generation']=='DETACHED' or c['state']['override']!='NONE' or
                      c['state']['lock']=='LOCKED' or stage_by_type[stage]['state']=='LOCKED' or
                      (architecture_style and doc['asset_bindings'].get(cid,{}).get('binding_mode')=='EXACT'))
    def add(slot,typ,semantic,stage,host=None,pos=(0,0,0),angle=0,params=None):
        cid=stable_id('cmp',bid,slot)
        mapped=(massing_point(pos,fh,floors,p.get('massing.taper',0),p.get('massing.offset',0))
                if stage in ('FACADE','DOORS','OPENINGS','EXTERIOR','ROOF','FIXTURES','LIGHTING','DESTRUCTION') else pos)
        transform=Transform(tuple(mapped),(math.cos(angle/2),0,0,math.sin(angle/2))).to_dict()
        c={'component_id':cid,'component_type':typ,'semantic':semantic,'slot_key':slot,'host_id':host,
           'transform':transform,'state':{'generation':'GENERATED','override':'NONE','lock':'UNLOCKED','health':'VALID'},
           'generator':{'id':'org.buildingcreator.'+typ.lower()+'.reference','version':'1.0.0','api_version':1},
           'seed':seed_for(seed,stage,slot),'parameters':params or {},'anchors':[], 'ports':[], 'clearances':[],
           'dependencies':([{'target_component_id':host,'type':'PLACEMENT','required':True}] if host else []),
           'extensions':{'org.buildingcreator.authoring':{'stage':stage}}}
        if stage in ('FACADE','DOORS','OPENINGS','EXTERIOR','ROOF','FIXTURES','LIGHTING','DESTRUCTION'):
            c['extensions']['org.buildingcreator.authoring']['nominal_position']=list(pos)
        c['anchors']=[{'anchor_id':stable_id('anc',cid,'origin'),'role':semantic,
                       'transform':Transform(space='LOCAL').to_dict()}]
        if architecture_style and typ=='OPENING':
            for label,direction in (('left',-1),('right',1)):
                c['anchors'].append({'anchor_id':stable_id('anc',cid,label),'role':'KIT.EDGE.'+label.upper(),
                    'transform':Transform((direction*c['parameters']['width_m']/2,0,0),space='LOCAL').to_dict()})
            if 'DOOR' in semantic:
                c['clearances']=[{'clearance_id':stable_id('clr',cid,'access'),'purpose':'ACCESS','shape':'BOX',
                    'transform':Transform((0,-1,0),space='LOCAL').to_dict(),
                    'dimensions':[c['parameters']['width_m']+.2,2,c['parameters']['height_m']]}]
        configured_generator=stage_configuration.get(stage,{}).get('generator_id')
        if configured_generator:
            c['generator']['id']=configured_generator
        previous=old.get(cid)
        if previous:
            for key,value in previous.items():
                if key not in c:
                    c[key]=value
            for namespace,payload in previous.get('extensions',{}).items():
                if not namespace.startswith('org.buildingcreator.'):
                    c['extensions'][namespace]=payload
            old_generator=previous.get('generator')
            if old_generator and not old_generator['id'].startswith('org.buildingcreator.') and not configured_generator:
                c['generator']=old_generator
        if previous and previous.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('seed_locked'):
            c['seed']=previous.get('seed',c['seed'])
            c['extensions']['org.buildingcreator.authoring']['seed_locked']=True
        if protected(cid,stage):
            c=previous
        components[cid]=c
        return cid
    if architecture_style:
        from building_creator.profiles.kit_assembly import assemble,validate_edits
        assemble(doc,architecture_style,add)
        validate_edits(doc,components,old)
        return _finalize(doc,components,old,stage_by_type,disabled)
    source_polygon=p['site.polygon'] if 'site.polygon' in p else archetype(p.get('building.archetype','RECTANGLE'),width,depth)
    polygon=setback(source_polygon,p.get('site.setback',0))
    estimate=len(polygon)*floors*bays*(2 if p.get('balcony.enabled') else 1)+100
    budget=int(p.get('optimization.component_budget',5000))
    if budget<100 or budget>50000:
        raise ValueError('Component budget must be between 100 and 50000')
    if estimate>budget and not p.get('optimization.allow_large_generation',False):
        raise ValueError(f'Estimated generation size {estimate} exceeds safety budget {budget}; reduce floors/bays or explicitly allow large generation')
    orientation=math.radians(p.get('site.orientation',0))
    polygon=[[x*math.cos(orientation)-y*math.sin(orientation),x*math.sin(orientation)+y*math.cos(orientation)] for x,y in polygon]
    footprint=add('site','FOOTPRINT','SITE.FOOTPRINT','SITE',params={'width_m':width,'depth_m':depth,'polygon':polygon})
    mass=add('massing','MASSING','BUILDING.MASSING','MASSING',footprint,params={
        'floor_count':floors,'floor_height_m':fh,'taper':p.get('massing.taper',0),'offset_x':p.get('massing.offset',0),
        'columns_enabled':p.get('structure.columns_enabled',True),'column_width_m':p.get('structure.column_width',.12),
        'column_inset_m':p.get('structure.column_inset',.2)})
    from building_creator.profiles.details import add_massing_details
    doc['extensions']['org.buildingcreator.authoring']['massing_details']=add_massing_details(
        p,polygon,floors,fh,footprint,mass,add)
    roof=add('roof','ROOF','ROOF.PITCHED' if p['roof.slope'] else 'ROOF.FLAT','ROOF',mass,
             pos=(0,0,floors*fh),angle=orientation if p['roof.slope'] else 0,
             params={'slope_deg':p['roof.slope'],'parapet_height_m':p.get('roof.parapet',.6)})
    door_id=None
    entrance_angle=orientation
    edges=[]
    for i,(a,b) in enumerate(zip(polygon,polygon[1:]+polygon[:1])):
        name=('front','right','back','left')[i] if len(polygon)==4 else ('front' if i==0 else f'edge_{i}')
        edges.append((name,((a[0]+b[0])/2,(a[1]+b[1])/2,0),math.dist(a,b),math.atan2(b[1]-a[1],b[0]-a[0])))
    for name,origin,w,angle in edges:
        from building_creator.profiles.facade import facade_settings,resolve_cell
        config=facade_settings(p,name,bays); region_bays=config['bays']; cells=[]; reserved=[]
        explicit_region=(not p.get('facade.linked',True) and isinstance(p.get('facade.regions',{}).get(name),dict)
                         and 'bays' in p.get('facade.regions',{}).get(name,{}))
        if len(polygon)!=4 and not explicit_region:
            target=max(.25,width/max(1,bays))
            region_bays=max(1,min(region_bays,round(w/target)))
            config=dict(config); config['bays']=region_bays
        facade=add('facade.'+name,'FACADE','FACADE.REGION.'+name.upper(),'FACADE',mass,origin,angle,
                   {'width_m':w,'height_m':floors*fh,'bay_count':region_bays})
        entrance_facade=p.get('entrance.facade','front')
        requested_bay=int(p.get('entrance.bay',0) or 0)
        entrance_index=region_bays//2 if requested_bay<=0 else min(region_bays-1,max(0,requested_bay-1))
        for floor in range(floors):
            for bay in range(region_bays):
                default_door=name==entrance_facade and floor==0 and bay==entrance_index
                classification=resolve_cell(p,name,floor+1,bay+1,'DOOR_MAIN' if default_door else 'WINDOW',settings=config)
                cells.append({'floor':floor+1,'bay':bay+1,'class':classification})
                u=-w/2+(bay+.5)*w/region_bays
                if classification in ('BLIND','SERVICE','RESERVED','EXCLUSION'):
                    if classification in ('RESERVED','EXCLUSION'):
                        reserved.append({'clearance_id':stable_id('clr',facade,floor,bay,'reserved'),
                            'purpose':'NO_PLACEMENT','shape':'BOX','transform':Transform((u,-.5,(floor+.5)*fh),space='LOCAL').to_dict(),
                            'dimensions':[w/region_bays,1,fh]})
                    continue
                door=classification.startswith('DOOR_') or classification=='GARAGE'
                ow=min(w/region_bays*.65,config['door_width'] if door else config['window_width'])
                oh=min(fh-.4,config['door_height'] if door else config['window_height'])
                v=floor*fh+(oh/2 if door else fh*.53)
                position=(origin[0]+u*math.cos(angle)+.02*math.sin(angle),
                          origin[1]+u*math.sin(angle)-.02*math.cos(angle),v)
                slot=f'facade.{name}.floor.{floor+1:02}.bay.{bay+1:02}.'+('door' if default_door else 'window')
                semantic=('OPENING.LOADING_DOCK' if classification=='DOOR_MAIN' and profile=='FACTORY' else
                    'OPENING.'+classification.replace('_','.') if classification!='WINDOW' else 'OPENING.WINDOW.RESIDENTIAL')
                safe_frame=max(.001,min(config['frame'],min(ow,oh)*.2))
                oid=add(slot,'OPENING',semantic,
                        'DOORS' if door else 'OPENINGS',facade,position,angle,
                        {'width_m':ow,'height_m':oh,'frame_m':safe_frame,'mullions':config['mullions'],
                         **({'entrance_profile':('CUSTOM' if profile=='FACTORY' and classification not in ('DOOR_MAIN','GARAGE')
                                                  else profile)} if door and p.get('door.design')=='PROFILE' else {}),
                         'facade_rect':[u-ow/2,v-oh/2,u+ow/2,v+oh/2]})
                if door:
                    if classification=='DOOR_MAIN':
                        door_id=oid
                        entrance_angle=angle
                    if not protected(oid,'DOORS'):
                        access_depth=3.2 if 'PORCH' in doc['capabilities'] else 2.
                        components[oid]['clearances']=[{'clearance_id':stable_id('clr',oid,'access'),
                            'purpose':'ACCESS','shape':'BOX','transform':Transform((0,-access_depth/2,0),space='LOCAL').to_dict(),
                            'dimensions':[ow+1,access_depth,oh]}]
                if classification=='WINDOW' and name=='front' and floor>0 and p['balcony.enabled']:
                    add(slot+'.balcony','EXTERIOR_STRUCTURE','EXTERIOR.BALCONY','EXTERIOR',oid,
                        (position[0]+.8*math.sin(angle),position[1]-.8*math.cos(angle),floor*fh),angle=angle,
                        params={'width_m':min(w/region_bays-.2,3),'depth_m':1.5})
        if not protected(facade,'FACADE'):
            components[facade]['parameters']['cells']=cells
            components[facade]['clearances']=reserved
    front_origin,front_width,front_angle=edges[0][1:]
    normal=(math.sin(front_angle),-math.cos(front_angle))
    entrance_normal=(math.sin(entrance_angle),-math.cos(entrance_angle))
    if p.get('entrance.canopy') and door_id:
        door_position=components[door_id]['extensions']['org.buildingcreator.authoring'].get('nominal_position',components[door_id]['transform']['position'])
        add('entrance.canopy','EXTERIOR_STRUCTURE','EXTERIOR.CANOPY','EXTERIOR',door_id,
            (door_position[0]+entrance_normal[0]*.8,door_position[1]+entrance_normal[1]*.8,p.get('canopy.height',2.6)),entrance_angle,
            {'width_m':p.get('canopy.width',3.),'depth_m':p.get('canopy.depth',1.5),
             'canopy':True,'railing':False,'support_height_m':p.get('canopy.height',2.6)})
    if 'PORCH' in doc['capabilities'] and door_id:
        pos=components[door_id]['extensions']['org.buildingcreator.authoring'].get('nominal_position',components[door_id]['transform']['position'])
        gap=min(2.4,max(1.2,components[door_id]['parameters']['width_m']+.2))
        add('porch','EXTERIOR_STRUCTURE','EXTERIOR.PORCH','EXTERIOR',door_id,(pos[0]+entrance_normal[0],pos[1]+entrance_normal[1],0),angle=entrance_angle,
            params={'width_m':3,'depth_m':2,'stairs':True,'step_rise_total_m':.09,'stair_width_m':gap,
                    'edges':[[[-1.5,1,0],[-1.5,-1,0],[-gap/2,-1,0]],
                             [[gap/2,-1,0],[1.5,-1,0],[1.5,1,0]]]})
    # Place equipment inside an actual footprint edge, then rotate its frame to that edge.
    roof_inset=setback(polygon,min(1.,width/3,depth/3))
    fixture_xy=[sum(point[axis] for point in roof_inset[:2])/2 for axis in (0,1)]
    roof_local_y=-fixture_xy[0]*math.sin(orientation)+fixture_xy[1]*math.cos(orientation)
    roof_local_ys=[-point[0]*math.sin(orientation)+point[1]*math.cos(orientation) for point in polygon]
    roof_ridge=(min(roof_local_ys)+max(roof_local_ys))/2
    roof_extent=(max(roof_local_ys)-min(roof_local_ys))/2
    envelope_scale=max(.2,1-p.get('massing.taper',0))
    if p['roof.slope']:
        # Mount above the highest roof point beneath the equipment footprint.
        near_ridge=max(0,abs(roof_local_y-roof_ridge)-.5)
        fixture_rise=(.18+max(0,roof_extent-near_ridge)*math.tan(math.radians(p['roof.slope'])))*envelope_scale
    else:
        minimum=min(x+y for x,y in polygon)
        fixture_rise=(.18+(sum(fixture_xy)+1-minimum)*math.tan(math.radians(1)))*envelope_scale
    fixture_kind=p.get('fixture.type','AC').upper()
    fixture_types={'AC':('FIXTURE.AC','DRAIN','PIPE'),
                   'VENT':('FIXTURE.VENT.INDUSTRIAL' if profile=='FACTORY' else 'FIXTURE.VENT','AIR','DUCT'),
                   'METER':('FIXTURE.METER.ELECTRIC','ELECTRIC','CABLE'),
                   'CCTV':('FIXTURE.CCTV','DATA','CABLE'),
                   'ANTENNA':('FIXTURE.ANTENNA','SIGNAL','CABLE')}
    if fixture_kind not in fixture_types:
        raise ValueError('Unsupported fixture type: '+fixture_kind)
    fixture_semantic,port_type,route_type=fixture_types[fixture_kind]
    fixture_host=roof; fixture_position=(*fixture_xy,floors*fh+fixture_rise+.45)
    if fixture_kind in ('METER','CCTV'):
        fixture_host=stable_id('cmp',bid,'facade.front')
        mount_u=-front_width/2+.3
        fixture_position=(front_origin[0]+mount_u*math.cos(front_angle)+normal[0]*.3,
                          front_origin[1]+mount_u*math.sin(front_angle)+normal[1]*.3,min(fh*.7,2.4))
    fixture=add('fixture.roof','FIXTURE',fixture_semantic,'FIXTURES',fixture_host,fixture_position,
                angle=front_angle,params={'fixture_kind':fixture_kind})
    port=stable_id('port',fixture,'drain')
    if not protected(fixture,'FIXTURES'):
        components[fixture]['ports']=[{'port_id':port,'type':port_type,'transform':Transform((0,-.3,0),space='LOCAL').to_dict(),
                                       'direction':[0,-1,0],'required':True,'compatible_route_types':[route_type]}]
    from building_creator.profiles.roof import layout as roof_layout
    shift=p.get('massing.offset',0)*floors
    fixture_center=components[fixture]['transform']['position']
    reserved=[[[fixture_center[0]-shift+dx,fixture_center[1]+dy] for dx,dy in
               ((-1.2,-1.2),(1.2,-1.2),(1.2,1.2),(-1.2,1.2))]]
    for volume in components.values():
        if volume['parameters'].get('detail_volume'):
            base=volume['transform']['position'][2]
            height=volume['parameters']['floor_count']*volume['parameters']['floor_height_m']
            if base+height>floors*fh:
                reserved.append([[x-shift,y] for x,y in volume['parameters']['polygon']])
    design=roof_layout(polygon,p,reserved=reserved)
    for item in design['items']:
        params={'roof_detail_kind':item['kind'],**{k:v for k,v in item.items()
                                                 if k not in ('slot','kind','xy','rise')}}
        if item['kind']=='WALKWAY':
            params['tiles']=[[x*envelope_scale,y*envelope_scale,z] for x,y,z in params['tiles']]
        add('roof.design.'+item['slot'],'EXTERIOR_STRUCTURE','ROOF.'+item['kind'],'ROOF',roof,
            (*item['xy'],floors*fh+item['rise']),
            angle=0 if item['kind']=='WALKWAY' else item['angle'],params=params)
    doc['extensions']['org.buildingcreator.authoring']['roof_layout']={
        'version':1,'design':design['design'],'omitted':design['omitted'],'reason':design['reason'],
        'placed':len(design['items'])}
    target_port=stable_id('port',footprint,'drain_outlet')
    exterior_corner=(polygon[1][0]+normal[0]*.8+math.cos(front_angle)*.35,
                     polygon[1][1]+normal[1]*.8+math.sin(front_angle)*.35)
    envelope_points=list(polygon)
    for component in components.values():
        if component['parameters'].get('detail_volume'):
            envelope_points.extend(component['parameters']['polygon'])
    projection=max(sum(point[i]*normal[i] for i in (0,1)) for point in envelope_points)+.8
    delta=max(0,projection-sum(exterior_corner[i]*normal[i] for i in (0,1)))
    exterior_corner=tuple(exterior_corner[i]+delta*normal[i] for i in (0,1))
    if not protected(footprint,'SITE'):
        components[footprint]['ports']=[{'port_id':target_port,'type':port_type+'_TERMINAL',
            'transform':Transform((*exterior_corner,0),space='LOCAL').to_dict(),
            'direction':[0,0,1],'required':False,'compatible_route_types':[route_type]}]
    add('mep.riser','MEP_ROUTE','MEP.'+route_type+'.'+port_type,'MEP',fixture,
        params={'start':[width/3,-.3,floors*fh+.4],'end':[*exterior_corner,0],
                'pins':[[*exterior_corner,floors*fh+fixture_rise+.4]],'source_port':port,'target_port':target_port,
                'route_type':route_type})
    route_component=components[stable_id('cmp',bid,'mep.riser')]
    if not protected(route_component['component_id'],'MEP'):
        route_component['parameters'].update(radius_m=p.get('mep.radius',.06),support_spacing_m=p.get('mep.support_spacing',1.5))
        for name in ('junctions','branches','pins'):
            if 'mep.'+name in p:
                route_component['parameters'][name]=p['mep.'+name]
    from building_creator.generators.vegetation.placement import scatter
    from building_creator.generators.vegetation.urban import validate_style
    from building_creator.core.semantic.spatial import clearance_bounds
    style=validate_style(p)
    urban=style in ('URBAN','PAINTERLY')
    plant_scale=p.get('vegetation.scale',1.)
    variation=p.get('vegetation.variation',.18)
    max_scale=plant_scale*(1+variation)
    wind_margin=p.get('vegetation.wind',0.) if style=='PAINTERLY' else 0.
    radius=(1.65+wind_margin)*max_scale if urban else .55
    placement=scatter(polygon,int(p.get('vegetation.count',0)),seed=seed_for(seed,'vegetation'),
        surfaces=p.get('vegetation.surfaces',()),
        clearances=[clearance_bounds(host,clearance) for host in components.values() for clearance in host['clearances']],
        spacing=max(p.get('vegetation.spacing',1.2),radius*2+.2) if urban else p.get('vegetation.spacing',1.2),
        radius=radius,height=4.4*max_scale if urban else 2.45,
        setback=p.get('vegetation.setback',1.2),pattern=p.get('vegetation.layout','SCATTER'),
        band_width=p.get('vegetation.band_width',2.),instance_budget=p.get('vegetation.budget',25000))
    for rank,(index,position,surface) in enumerate(zip(placement['candidate_indices'],placement['positions'],placement['surface_ids'])):
        kind=('TREE','TREE','SHRUB','GRASS','TREE')[rank%5] if urban else 'TREE'
        cid=add(f'vegetation.{index}','VEGETATION','VEGETATION.'+kind,'VEGETATION',footprint,position,
                params={'placement_surface':surface,**({'style':style,'plant_kind':kind,'variant':0,
                        'quality':p.get('vegetation.quality','STANDARD'),
                        **({'density':p.get('vegetation.density',1.),'wind':p.get('vegetation.wind',0.),
                            'planters':p.get('vegetation.planters',True)}
                           if style=='PAINTERLY' else {})} if urban else {})})
        if urban and not protected(cid,'VEGETATION'):
            plant_seed=components[cid]['seed']
            components[cid]['parameters']['variant']=seed_for(plant_seed,'variant')%3
            factor=plant_scale*(1+variation*(2*(seed_for(plant_seed,'size')/2**64)-1))
            angle=(seed_for(plant_seed,'turn')%4)*math.pi/2
            components[cid]['transform']['scale']=[factor]*3
            components[cid]['transform']['rotation_quaternion']=[math.cos(angle/2),0,0,math.sin(angle/2)]
    doc['extensions']['org.buildingcreator.authoring']['vegetation_placement']={
        'metrics':placement['metrics'],'warnings':placement['warnings']}
    for side in (-1,1):
        reference=components[door_id]['extensions']['org.buildingcreator.authoring'].get('nominal_position',components[door_id]['transform']['position']) if door_id else front_origin
        add(f'light.{side}','LIGHT','LIGHT.FIXTURE','LIGHTING',door_id or mass,
            (reference[0]+side*2*math.cos(entrance_angle)+entrance_normal[0],
             reference[1]+side*2*math.sin(entrance_angle)+entrance_normal[1],2.5),params={'energy':p.get('lighting.energy',80)})
    if p.get('destruction.enabled'):
        damage_width=p.get('destruction.width',1.); damage_height=p.get('destruction.height',.5)
        damage_u=p.get('destruction.u',0.); damage_v=p.get('destruction.v',fh)
        damage_state=p.get('destruction.state','SURFACE').upper()
        add('damage.front','DAMAGE','DAMAGE.'+damage_state,'DESTRUCTION',stable_id('cmp',bid,'facade.front'),
            (front_origin[0]+damage_u*math.cos(front_angle)+normal[0]*.13,
             front_origin[1]+damage_u*math.sin(front_angle)+normal[1]*.13,damage_v),angle=front_angle,
            params={'failure_state':damage_state,'width_m':damage_width,'height_m':damage_height,
                    'severity':p.get('destruction.severity',.5),
                    'facade_rect':[damage_u-damage_width/2,damage_v-damage_height/2,
                                   damage_u+damage_width/2,damage_v+damage_height/2]})
    return _finalize(doc,components,old,stage_by_type,disabled)


def _finalize(doc,components,old,stage_by_type,disabled):
    locked_stages={s for s,node in stage_by_type.items() if node['state']=='LOCKED'}
    stage_of=lambda c:c.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('stage')
    components={cid:c for cid,c in components.items() if stage_of(c) not in locked_stages}
    for cid,c in old.items():
        if cid not in components and (c['state']['generation']=='DETACHED' or c['state']['override']!='NONE' or
                                      c['state']['lock']=='LOCKED' or stage_of(c) in locked_stages or
                                      doc['asset_bindings'].get(cid,{}).get('binding_mode')=='EXACT'):
            components[cid]=c
    # Committed overrides and exact bindings retain their transitive required hosts.
    preserved={cid for cid,c in components.items() if preserve_population(c,doc)}
    pending=[components[cid] for cid in preserved]
    while pending:
        c=pending.pop()
        refs=[c.get('host_id')]+[d['target_component_id'] for d in c['dependencies'] if d.get('required',True)]
        for ref in refs:
            if ref and ref not in preserved:
                if ref not in components and ref in old:
                    components[ref]=old[ref]
                if ref in components:
                    preserved.add(ref); pending.append(components[ref])
    evaluation_doc={**doc,'components':components}
    dimensions=control_dimensions(evaluation_doc)
    excluded={cid for cid,c in components.items() if cid not in preserved and
              (stage_of(c) in disabled or not population_selected(c,component_controls(c,evaluation_doc,dimensions=dimensions)[1]))}
    for cid in excluded:
        del components[cid]
    # Disabled/unselected hosts remove only unprotected dependents; do not
    # resurrect old disabled hosts for ordinary auto-generated descendants.
    while True:
        invalid=[cid for cid,c in components.items() if cid not in preserved and any(ref and ref not in components
                 for ref in [c.get('host_id')]+[d['target_component_id'] for d in c['dependencies'] if d.get('required',True)])]
        if not invalid:
            break
        for cid in invalid:
            del components[cid]
    doc['asset_bindings']={cid:value for cid,value in doc['asset_bindings'].items() if cid in components}
    doc['components']=components
    return BuildingBlueprint(doc)


def _documents(documents,identity):
    values=list(documents.values() if isinstance(documents,dict) else documents)
    result={value[identity]:value for value in values}
    if len(result)!=len(values):
        raise ValueError('Duplicate authoring document identity: '+identity)
    return result
