"""New-draft groves and open lawn, frozen into existing vegetation authority."""
import math
from building_creator.core.values import digest,seed_for

FIELDS=('path_width','grove_radius','tree_spacing','open_radius','facility_spacing')
DEFAULTS=dict(path_width=2.2,grove_radius=16.,tree_spacing=6.,open_radius=18.,facility_spacing=36.)
RECEIPT='org.buildingcreator.green_creation'


def options(size,values):
    if set(values)-set(FIELDS):raise ValueError('지원하는 녹지 작성 설정만 명시하세요.')
    result={**DEFAULTS,**values}
    for k,lo,hi in [('path_width',1.2,4.),('grove_radius',8.,size*.18),('tree_spacing',4.,12.),('open_radius',8.,size*.22),('facility_spacing',16.,size*.6)]:
        v=result[k]
        if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError('녹지 설정 범위 밖: '+k+' / '+str(lo)+'–'+str(hi)+'m')
    if result['grove_radius']<result['tree_spacing']*1.5:raise ValueError('명시한 수목 간격에 비해 군락 반경이 작습니다. 군락·간격을 조절하세요.')
    return result


def populate(d,scope,cfg):
    """Called only for a fresh green draft, never to replace an existing grove.

    The optional receipt describes creation inputs. Frozen rows and the existing
    protection/removal ledger remain the only live point authority; subsequent
    brushes and direct edits do not trigger a hidden recipe replay.
    """
    from building_creator.generators.environment import tile_layout,surface_sampler
    from building_creator.core.vegetation import KEY,DENSE_VERSION,freeze,PlacementProtection,plant_radius
    from building_creator.core.vegetation_catalog import encode
    gid=scope['ground_id'];ground=d['grounds'][gid];a,b,c,e=ground['bounds'];size=c-a
    centers=[[-.29*size,-.29*size],[.29*size,-.29*size],[-.29*size,.29*size],[.29*size,.29*size]]
    tiles=list(tile_layout(ground));samplers={};protection=PlacementProtection(d,gid);groups={k:[] for k in ('TREE','SHRUB','GRASS','ROCK')};entities={};skipped={}
    def sample(x,y):
        for cell,box in tiles:
            if box[0]<=x<=box[2] and box[1]<=y<=box[3]:
                if cell not in samplers:samplers[cell]=surface_sampler(ground,box,list(d['sites'].values()),list(d['roads'].values()),d['strokes'])
                return samplers[cell](x,y)
        raise ValueError('명시한 녹지 지면 범위 밖입니다.')
    for kind in groups:
        step={'TREE':cfg['tree_spacing'],'SHRUB':cfg['tree_spacing']*.55,'GRASS':3.,'ROCK':cfg['tree_spacing']*.9}[kind]
        for ix in range(math.floor(a/step),math.ceil(c/step)):
            for iy in range(math.floor(b/step),math.ceil(e/step)):
                n=seed_for(d['seed'],'green-grove-v1',kind,ix,iy);unit=lambda shift:((n>>shift)&65535)/65535
                x,y=(ix+.25+.5*unit(0))*step,(iy+.25+.5*unit(16))*step
                nearest=min(range(len(centers)),key=lambda i:math.dist([x,y],centers[i]));distance=math.dist([x,y],centers[nearest]);open_area=math.hypot(x,y)<cfg['open_radius']
                if kind in ('TREE','SHRUB') and (open_area or distance>cfg['grove_radius']+(2. if kind=='SHRUB' else 0.)):continue
                if kind=='ROCK' and (open_area or distance>cfg['grove_radius']+3. or unit(32)>.20):continue
                if kind=='GRASS' and unit(32)>(.75 if open_area else .45):continue
                scale=(.8+.3*unit(48)) if kind=='TREE' else .7+.3*unit(48);radius=plant_radius(kind,scale)
                if not a+radius<x<c-radius or not b+radius<y<e-radius:continue
                if kind!='GRASS' and math.hypot(x,y)-radius<cfg['open_radius']:continue
                why=protection.reason(x,y,radius)
                if why:skipped[why]=skipped.get(why,0)+1;continue
                z=sample(x,y);family=nearest%3 if kind=='TREE' else nearest%2 if kind=='SHRUB' else n%4 if kind=='ROCK' else 0
                key=digest(['green-grove-v1',d['seed'],kind,ix,iy]);groups[kind].append([x,y,z,scale,unit(16)*math.tau,encode(kind,family,(n>>32)%3),key]);entities[key]={'source':'GREEN_GROVE_V1','grove':nearest if kind!='GRASS' else None,'manual':False}
    # Reject an unsatisfied draft explicitly instead of silently omitting a grove.
    for i in range(4):
        if not any(entities[p[6]]['grove']==i for p in groups['TREE']):raise ValueError('수목 군락이 보행·휴게 여유와 충돌해 생성되지 않습니다: '+str(i+1))
    settings={**{k:scope[k] for k in ('ground_id','owner_id','frame_id')},'resource_version':6,'resource_base':4,'seed':d['seed'],'exclusions':[],
              'extensions':{KEY:{'version':DENSE_VERSION,'entities':entities,'removed':{},'exclusion_discs':[],'strokes':[]},
                            RECEIPT:{'version':'1.0.0','options':dict(cfg),'grove_centers':centers,'counts':{k:len(v) for k,v in groups.items()},'protected_candidates':skipped}}}
    d['vegetation']={gid:freeze(settings,groups)}
