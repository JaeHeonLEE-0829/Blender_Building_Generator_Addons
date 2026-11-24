"""Versioned city layout, independent of Blender and of building geometry."""
from copy import deepcopy
import json
import math
from building_creator.core.values import canonical_json,digest,new_id,validate_id,stable_id
from building_creator.core.contracts.generation import GenerationPlan,PlannedComponent

FORMAT='org.buildingcreator.city'
VERSION='1.0.0'
LINKED_VERSION='1.1.0'
VILLAGE_VERSION='1.2.0'


class CityDocument:
    def __init__(self,document=None):
        self.data=deepcopy(document) if document is not None else {
            'format':FORMAT,'version':VERSION,'city_id':new_id('city'),'revision':0,
            'designs':{},'placements':{},'extensions':{}}
        self.read_only=self.data.get('format')!=FORMAT or self.data.get('version') not in (VERSION,LINKED_VERSION,VILLAGE_VERSION)
        if not self.read_only:
            self.validate()

    @classmethod
    def loads(cls,text):
        def unique_pairs(items):
            result={}
            for key,value in items:
                if key in result: raise ValueError('Duplicate city JSON key: '+key)
                result[key]=value
            return result
        return cls(json.loads(text,object_pairs_hook=unique_pairs))

    @property
    def building_id(self):
        # Transaction context owner; design IDs remain BuildingBlueprint IDs.
        return self.data['city_id']

    @property
    def hash(self):
        return digest(self.data)

    def dumps(self):
        return canonical_json(self.data)

    def to_dict(self):
        return deepcopy(self.data)

    def edited(self,change):
        if self.read_only:
            raise ValueError('Newer city format is read-only / 새 도시 형식은 읽기 전용입니다')
        value=self.to_dict(); change(value)
        if value==self.data:
            return self
        value['revision']+=1
        return CityDocument(value)

    def validate(self):
        canonical_json(self.data)
        validate_id(self.building_id,'city')
        if type(self.data['revision']) is not int or self.data['revision']<0:
            raise ValueError('Invalid city revision')
        for did,design in self.data['designs'].items():
            validate_id(did,'bldg')
            if design['design_id']!=did or not isinstance(design['name'],str):
                raise ValueError('Invalid city design reference')
        for pid,p in self.data['placements'].items():
            validate_id(pid,'plc')
            if p['placement_id']!=pid or p['design_id'] not in self.data['designs']:
                raise ValueError('Invalid placement design reference')
            values=[*p['position'],p['yaw'],p['clearance']]
            if len(p['position'])!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in values):
                raise ValueError('Invalid placement transform')
            if p['clearance']<0:
                raise ValueError('Placement clearance must not be negative')
            if 'site_id' in p:
                if self.data['version'] not in (LINKED_VERSION,VILLAGE_VERSION):
                    raise ValueError('Ground binding requires an explicit City 1.1 transition')
                validate_id(p['site_id'],'site')
                validate_id(p['environment_id'],'env')
            if self.data['version']==VILLAGE_VERSION:
                validate_id(p.get('frame_id'),'frame')
                validate_id(p.get('environment_id'),'env')
                if p.get('owner_id') != p['environment_id']:
                    validate_id(p.get('owner_id'),'vlg')
                if p.get('parcel_id'):validate_id(p['parcel_id'],'parcel')

    def connect_site(self,placement_id,environment_id,site_id):
        """Explicit migration only; merely opening a 1.0 city never changes it."""
        def connect(d):
            if d['version']!=VILLAGE_VERSION:d['version']=LINKED_VERSION
            d['placements'][placement_id].update(environment_id=environment_id,site_id=site_id)
        return self.edited(connect)

    def world_placements(self,frames=None):
        from building_creator.core.frames import placement_in_world
        return {pid:placement_in_world(p,frames) for pid,p in self.data['placements'].items()}

    def plan(self,frames=None):
        if self.read_only:
            raise ValueError('Newer city format cannot be realized')
        components=[]
        for did,design in sorted(self.data['designs'].items()):
            cid=stable_id('cmp',self.building_id,'design',did)
            components.append(PlannedComponent.create(
                {'component_id':cid,'state':{'generation':'GENERATED'}},
                {'kind':'CITY_DESIGN',**design}))
        world=self.world_placements(frames)
        for pid,p in sorted(world.items()):
            components.append(PlannedComponent.create(
                {'component_id':stable_id('cmp',self.building_id,'placement',pid),'state':{'generation':'GENERATED'}},
                {'kind':'CITY_PLACEMENT',**p}))
        frame_keys={p['frame_id'] for p in self.data['placements'].values() if p.get('frame_id')}
        inputs=digest([self.hash,{k:frames[k] for k in sorted(frame_keys)}]) if frame_keys else self.hash
        return GenerationPlan(self.building_id,inputs,tuple(components))


def placement(design_id,position=(0,0,0),yaw=0,clearance=.5,placement_id=None):
    return {'placement_id':placement_id or new_id('plc'),'design_id':design_id,
            'position':list(position),'yaw':yaw,'clearance':clearance,'extensions':{}}


def footprint(parameters):
    """Conservative authored site rectangle; decorations are not mesh collisions."""
    return {'width':parameters.get('site.width',18.),'depth':parameters.get('site.depth',10.),
            'height':parameters.get('building.floor_count',5)*parameters.get('building.floor_height',2.8)+2,
            'angle':math.radians(parameters.get('site.orientation',0)),
            'front':{'front':-math.pi/2,'back':math.pi/2,'left':math.pi,'right':0}.get(
                parameters.get('entrance.facade','front'),-math.pi/2)}


def corners(p,shape,extra=0):
    w=shape['width']/2+p.get('clearance',0)+extra
    d=shape['depth']/2+p.get('clearance',0)+extra
    angle=p['yaw']+shape.get('angle',0); c,s=math.cos(angle),math.sin(angle)
    x,y,z=p['position']
    return [(x+c*u-s*v,y+s*u+c*v,z) for u,v in ((-w,-d),(w,-d),(w,d),(-w,d))]


def overlaps(a,b):
    """SAT for upright oriented footprints, touching edges are permitted."""
    for poly in (a,b):
        for first,last in zip(poly,poly[1:]+poly[:1]):
            axis=(-(last[1]-first[1]),last[0]-first[0])
            left=[p[0]*axis[0]+p[1]*axis[1] for p in a]
            right=[p[0]*axis[0]+p[1]*axis[1] for p in b]
            if max(left)<=min(right)+1e-7 or max(right)<=min(left)+1e-7:
                return False
    return True


def collisions(candidate,shape,others,shapes,exclude=None):
    box=corners(candidate,shape)
    return [pid for pid,p in others.items() if pid!=exclude and
            overlaps(box,corners(p,shapes[p['design_id']]))]


def snap(candidate,shape,others,shapes,grid=1.,align_distance=.75,exclude=None):
    """Grid first; nearby center/edge alignment in a neighbor's local frame."""
    result=deepcopy(candidate)
    if grid>0:
        result['position'][:2]=[round(v/grid)*grid for v in result['position'][:2]]
    if align_distance<=0:
        return result
    best=None
    for pid,p in others.items():
        if pid==exclude:
            continue
        other=shapes[p['design_id']]
        angle=p['yaw']+other.get('angle',0)
        delta=(result['yaw']+shape.get('angle',0)-angle+math.pi/4)%(math.pi/2)-math.pi/4
        if abs(delta)>math.radians(8):
            continue
        c,s=math.cos(angle),math.sin(angle)
        dx=result['position'][0]-p['position'][0]; dy=result['position'][1]-p['position'][1]
        u,v=c*dx+s*dy,-s*dx+c*dy
        own_angle=result['yaw']+shape.get('angle',0)-angle-delta
        w=abs(math.cos(own_angle))*shape['width']+abs(math.sin(own_angle))*shape['depth']
        d=abs(math.sin(own_angle))*shape['width']+abs(math.cos(own_angle))*shape['depth']
        gap=result.get('clearance',0)+p.get('clearance',0)
        targets_u=(0,(other['width']+w)/2+gap,-(other['width']+w)/2-gap,
                   (other['width']-w)/2,-(other['width']-w)/2)
        targets_v=(0,(other['depth']+d)/2+gap,-(other['depth']+d)/2-gap,
                   (other['depth']-d)/2,-(other['depth']-d)/2)
        # Ignore remote lines extending infinitely from far-away buildings.
        if abs(u)>(other['width']+w)/2+gap+align_distance*2 or abs(v)>(other['depth']+d)/2+gap+align_distance*2:
            continue
        tu=min(targets_u,key=lambda t:abs(t-u)); tv=min(targets_v,key=lambda t:abs(t-v))
        du,dv=abs(tu-u),abs(tv-v)
        if min(du,dv)>align_distance:
            continue
        score=min(du,dv)
        if best is None or score<best[0]:
            nu=tu if du<=align_distance else u; nv=tv if dv<=align_distance else v
            best=(score,[p['position'][0]+c*nu-s*nv,p['position'][1]+s*nu+c*nv,result['position'][2]],delta)
    if best:
        result['position']=best[1]; result['yaw']-=best[2]
    return result
