"""Environment authority and spatial constraints. No Blender objects live here.

Distances are meters in scene space. External surfaces are references, never terrain
commands. A site's stable identity belongs to a placement, not a shared design.
"""
from copy import deepcopy
import json
import hashlib
import math
from collections import OrderedDict
from threading import RLock
from building_creator.core.values import canonical_json, digest, new_id, validate_id
from building_creator.core.city import overlaps

_validation_receipts=OrderedDict()
_validation_receipt_lock=RLock()

def _plain_json(value):
    t=type(value)
    if t in (str,int,float,bool,type(None)):return True
    if t is list:return all(_plain_json(v) for v in value)
    if t is dict:return all(type(k) is str and _plain_json(v) for k,v in value.items())
    return False

FORMAT = 'org.buildingcreator.environment'
VERSION = '1.0.0'
VILLAGE_VERSION = '1.1.0'
GROUND_VERSION = '1.2.0'
APPLICATION_VERSION = '1.3.0'
REGION_VERSION = '1.4.0'
PARCEL_VERSION = '1.5.0'
VEGETATION_VERSION = '1.6.0'
ROAD_VERSION = '1.7.0'
JUNCTION_VERSION = '1.8.0'
NETWORK_VERSION = '1.9.0'
FENCE_VERSION = '1.10.0'
SHARED_FENCE_VERSION = '1.11.0'
MOVEMENT_VERSION = '1.12.0'
RECONNECT_VERSION = '1.13.0'
YARD_VERSION = '1.14.0'
ACCESS_VERSION = '1.15.0'
FACILITY_VERSION = '1.16.0'
FACILITY_SURFACE_VERSION = '1.17.0'
ROAD_CROSSING_VERSION = '1.18.0'
ROAD_SIGN_VERSION = '1.19.0'
UTILITY_VERSION = '1.20.0'
GROUND_RESOURCE_VERSION = '1.21.0'
LANE_VERSION = '1.22.0'
CURVE_VERSION = '1.23.0'
FENCE_TOPOLOGY_VERSION = '1.24.0'
YARD_COLLECTION_VERSION = '1.25.0'
FENCE_SEAM_VERSION = '1.26.0'
SHARED_BOUNDARY_SPAN_VERSION = '1.27.0'
PROTECTED_SURFACE_VERSION = '1.28.0'
ROAD_CONNECTION_VERSION = '1.29.0'
VEGETATION_ASSET_VERSION = '1.30.0'
EXACT_GROUND_NORMAL_VERSION = '1.31.0'
CURVED_FRONTAGE_VERSION = '1.32.0'
FACILITY_ASSET_VERSION = '1.33.0'
FACILITY_ARCHIVE_VERSION = '1.34.0'
FENCE_ASSET_VERSION = '1.35.0'
FENCE_ARCHIVE_VERSION = '1.36.0'
WATER_VERSION = '1.37.0'
BRIDGE_VERSION = '1.38.0'
COAST_VERSION = '1.39.0'
CULTIVATION_VERSION = '1.40.0'
MIXED_LANDSCAPE_VERSION = '1.41.0'
WATER_FRONTAGE_VERSION = '1.42.0'

def latest_version(*values):
    return max(values,key=lambda v:tuple(map(int,v.split('.'))))

REGIONS = ('MOUNTAIN', 'SEA', 'VALLEY', 'COUNTRYSIDE', 'COMMERCIAL', 'INDUSTRIAL', 'RESIDENTIAL', 'GREEN')


class EnvironmentDocument:
    def __init__(self, data=None, *, local=False):
        self._local=local  # Internal generator projection, never serialized authority.
        self.data = deepcopy(data) if data is not None else {
            'format': FORMAT, 'version': VERSION, 'environment_id': new_id('env'),
            'revision': 0, 'seed': 42, 'expression': 'ANIME', 'grounds': {},
            'regions': {}, 'roads': {}, 'sites': {}, 'water_nodes': {},
            'water_edges': {}, 'strokes': [], 'vegetation': {}, 'extensions': {}}
        self.read_only = (self.data.get('format') != FORMAT or self.data.get('version') not in (VERSION,VILLAGE_VERSION,GROUND_VERSION,APPLICATION_VERSION,REGION_VERSION,PARCEL_VERSION,VEGETATION_VERSION,ROAD_VERSION,JUNCTION_VERSION,NETWORK_VERSION,FENCE_VERSION,SHARED_FENCE_VERSION,MOVEMENT_VERSION,RECONNECT_VERSION,YARD_VERSION,ACCESS_VERSION,FACILITY_VERSION,FACILITY_SURFACE_VERSION,ROAD_CROSSING_VERSION,ROAD_SIGN_VERSION,UTILITY_VERSION,GROUND_RESOURCE_VERSION,LANE_VERSION,CURVE_VERSION,FENCE_TOPOLOGY_VERSION,YARD_COLLECTION_VERSION,FENCE_SEAM_VERSION,SHARED_BOUNDARY_SPAN_VERSION,PROTECTED_SURFACE_VERSION,ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') or
                          self.data.get('resource_version',1) not in (1,2,3,4,5,6) or any(
                              v.get('resource_version',1) not in (1,2,3,4,5,6) for category in ('vegetation','villages') for v in self.data.get(category,{}).values()))
        if not self.read_only and self.data['version'] == '1.49.0':
            self.read_only = any(
                edge.get('joint_style', 'SEPARATE') not in ('SEPARATE', 'INTEGRAL')
                for fence in self.data.get('fences', {}).values()
                for edge in fence['edges'].values()
            )
        if not self.read_only:
            self.read_only=any(s.get('extensions',{}).get('org.buildingcreator.vegetation_edit',{}).get('version','1.0.0') not in ('1.0.0','1.1.0','1.2.0','1.3.0') for s in self.data.get('vegetation',{}).values())
        if not self.read_only:
            from building_creator.application.commands.vegetation_resources import KEY as COPIED_VEGETATION,SUPPORTED as COPY_VERSIONS
            self.read_only=any(COPIED_VEGETATION in v.get('extensions',{}) and (v['extensions'][COPIED_VEGETATION].get('version') not in COPY_VERSIONS or (self.data['version'] not in (VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local)) for v in self.data.get('vegetation',{}).values())
        if not self.read_only:
            self.read_only=any(r.get('extensions',{}).get('org.buildingcreator.road_edit',{}).get('version','1.0.0')!='1.0.0' for r in self.data.get('roads',{}).values())
        if not self.read_only:
            self.read_only=any(s.get('extensions',{}).get('org.buildingcreator.parcel_movement',{}).get('version','1.0.0')!='1.0.0' for s in self.data.get('sites',{}).values())
        if not self.read_only:
            self.read_only=any(p.get('extensions',{}).get('org.buildingcreator.road_frontage',{}).get('entry_target',{}).get('version','1.0.0')!='1.0.0' for p in self.data.get('parcels',{}).values())
        if not self.read_only:
            from building_creator.core.road_frontage import KEY as FRONTAGE_KEY,SUPPORTED as FRONTAGE_SUPPORTED,CURVED_VERSION
            for parcel in self.data.get('parcels',{}).values():
                front=parcel.get('extensions',{}).get(FRONTAGE_KEY)
                if front is None:continue
                if not isinstance(front,dict) or front.get('version') not in FRONTAGE_SUPPORTED or (front.get('version')==CURVED_VERSION and self.data['version'] not in (CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local):
                    self.read_only=True;break
        if not self.read_only:
            from building_creator.core.water_frontage import KEY as WATER_FRONTAGE,VERSION as WATER_FRONTAGE_SCHEMA
            self.read_only=any(WATER_FRONTAGE in p.get('extensions',{}) and (not isinstance(p['extensions'][WATER_FRONTAGE],dict) or p['extensions'][WATER_FRONTAGE].get('version')!=WATER_FRONTAGE_SCHEMA or (self.data['version'] not in (WATER_FRONTAGE_VERSION,'1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local)) for p in self.data.get('parcels',{}).values())
        if not self.read_only:
            from building_creator.core.yards import known
            self.read_only=any(isinstance(p.get('yard'),dict) and ('yard_id' in p['yard'] or 'patches' in p['yard']) and not known(p['yard']) for p in self.data.get('parcels',{}).values())
        if not self.read_only:
            from building_creator.core.yards import patches
            from building_creator.core.industrial_clearance import KEY as INDUSTRIAL_CLEARANCE,VERSION as INDUSTRIAL_SCHEMA
            self.read_only=any(INDUSTRIAL_CLEARANCE in y.get('extensions',{}) and (not isinstance(y['extensions'][INDUSTRIAL_CLEARANCE],dict) or y['extensions'][INDUSTRIAL_CLEARANCE].get('version')!=INDUSTRIAL_SCHEMA or (self.data['version'] not in ('1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local)) for p in self.data.get('parcels',{}).values() for y in patches(p.get('yard')))
        if not self.read_only:
            from building_creator.core.access_surface import KEY as ACCESS_SURFACE,VERSIONS as ACCESS_SURFACE_SCHEMAS,ENTRY_VERSION as ACCESS_ENTRY_SCHEMA,ENVIRONMENT_VERSION as ACCESS_SURFACE_ENV
            def unknown_access_surface(site):
                value=site.get('extensions',{}).get(ACCESS_SURFACE)
                if not isinstance(value,dict) or value.get('version') not in ACCESS_SURFACE_SCHEMAS:return True
                if value['version']==ACCESS_ENTRY_SCHEMA:
                    turn=value.get('entry_turn')
                    if not isinstance(turn,dict) or turn.get('version')!='1.0.0':return True
                    return not self._local and self.data['version'] not in (ACCESS_SURFACE_ENV,'1.46.0','1.47.0','1.48.0','1.49.0')
                return not self._local and self.data['version'] not in ('1.44.0',ACCESS_SURFACE_ENV,'1.45.0','1.46.0','1.47.0','1.48.0','1.49.0')
            self.read_only=any(ACCESS_SURFACE in s.get('extensions',{}) and unknown_access_surface(s) for s in self.data['sites'].values())
        if not self.read_only:
            from building_creator.core.industrial_service import records as service_records,VERSIONS as SERVICE_SCHEMAS,environment_version as service_environment
            self.read_only=any(not isinstance(v,dict) or v.get('version') not in SERVICE_SCHEMAS or (not self._local and latest_version(self.data['version'],service_environment(v))!=self.data['version']) for pid,y,u,v in service_records(self.data))
        if not self.read_only:
            from building_creator.core.access import metadata,KEY as ACCESS_EDIT
            self.read_only=any(ACCESS_EDIT in s.get('extensions',{}) and (not isinstance(metadata(s),dict) or metadata(s).get('version')!='1.0.0') for s in self.data['sites'].values())
        if not self.read_only:
            from building_creator.core.facility_archive import KEY as FACILITY_ARCHIVE, MAPPING_KEY as FACILITY_MAPPING, known as known_facility_archive, mapping_known
            self.read_only=any(FACILITY_ARCHIVE in v.get('extensions',{}) and
                (not known_facility_archive(v['extensions'][FACILITY_ARCHIVE]) or
                 (self.data['version'] not in (FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local))
                for v in self.data.get('villages',{}).values())
            if not self.read_only:
                self.read_only=any(FACILITY_MAPPING in v.get('extensions',{}) and not mapping_known(v['extensions'][FACILITY_MAPPING]) for v in self.data.get('villages',{}).values())
        if not self.read_only:
            from building_creator.core.fence_archive import KEY as FENCE_ARCHIVE,known as known_fence_archive
            self.read_only=any(FENCE_ARCHIVE in v.get('extensions',{}) and
                (self.data['version']!=FENCE_ARCHIVE_VERSION or not known_fence_archive(v['extensions'][FENCE_ARCHIVE]) or
                 any(f.get('owner_id')!=vid for f in v['extensions'][FENCE_ARCHIVE]['fences'].values()))
                for vid,v in self.data.get('villages',{}).items())
        if not self.read_only:
            from building_creator.core.fence_assets import KEY as FENCE_ASSETS,known as known_fence_assets
            self.read_only=any(FENCE_ASSETS in f.get('extensions',{}) and
                (not known_fence_assets(f['extensions'][FENCE_ASSETS]) or
                 (self.data['version'] not in (FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local))
                for f in self.data.get('fences',{}).values())
        if not self.read_only:
            from building_creator.core.facilities import known
            self.read_only=any(('facility_schema_version' in v and not known(v)) or
                               ('asset_copy' in v and self.data['version'] not in (FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local)
                               for v in self.data.get('facilities',{}).values())
        if not self.read_only:
            from building_creator.core.road_crossings import known
            self.read_only=any(not known(v) for j in self.data.get('road_junctions',{}).values() for v in j.get('crossings',{}).values())
        if not self.read_only:
            from building_creator.core.utility_connections import known
            self.read_only=any(not known(v) for v in self.data.get('utility_spans',{}).values())
        if not self.read_only:
            from building_creator.core.facility_surface import ROADSIDE_ENVIRONMENT_VERSION
            self.read_only=not self._local and any(v.get('surface_binding',{}).get('mode')=='ROADSIDE' and latest_version(self.data['version'],ROADSIDE_ENVIRONMENT_VERSION)!=self.data['version'] for v in self.data.get('facilities',{}).values())
        if not self.read_only:
            from building_creator.application.commands.ground_resources import KEY,SUPPORTED as RESOURCE_VERSIONS
            self.read_only=any(KEY in g.get('extensions',{}) and (not isinstance(g['extensions'][KEY],dict) or g['extensions'][KEY].get('version') not in RESOURCE_VERSIONS) for g in self.data['grounds'].values())
        if not self.read_only:
            from building_creator.core.road_lanes import layout,known,ENVIRONMENT_VERSION,KEY as LANE_KEY
            self.read_only=any(LANE_KEY in r.get('extensions',{}) and (not known(layout(r)) or (self.data['version'] not in (ENVIRONMENT_VERSION,CURVE_VERSION,FENCE_TOPOLOGY_VERSION,YARD_COLLECTION_VERSION,FENCE_SEAM_VERSION,SHARED_BOUNDARY_SPAN_VERSION,PROTECTED_SURFACE_VERSION,ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local)) for r in self.data['roads'].values())
        if not self.read_only:
            from building_creator.core.road_curves import data,known,ENVIRONMENT_VERSION,KEY as CURVE_KEY
            self.read_only=any(CURVE_KEY in r.get('extensions',{}) and (not known(data(r)) or (self.data['version'] not in (ENVIRONMENT_VERSION,FENCE_TOPOLOGY_VERSION,YARD_COLLECTION_VERSION,FENCE_SEAM_VERSION,SHARED_BOUNDARY_SPAN_VERSION,PROTECTED_SURFACE_VERSION,ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local)) for r in self.data.get('roads',{}).values())
        if not self.read_only:
            from building_creator.core.fence_topology import KEY as FENCE_TOPOLOGY_KEY,known as known_fence_topology
            mapped=FENCE_TOPOLOGY_KEY in self.data.get('extensions',{}) or any(FENCE_TOPOLOGY_KEY in f.get('extensions',{}) or any('identity_fence_id' in e for e in f.get('edges',{}).values()) for f in self.data.get('fences',{}).values())
            self.read_only=mapped and ((self.data['version'] not in (FENCE_TOPOLOGY_VERSION,YARD_COLLECTION_VERSION,FENCE_SEAM_VERSION,SHARED_BOUNDARY_SPAN_VERSION,PROTECTED_SURFACE_VERSION,ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local) or not known_fence_topology(self.data.get('extensions',{}).get(FENCE_TOPOLOGY_KEY)))
            if not self.read_only:self.read_only=any(FENCE_TOPOLOGY_KEY in f.get('extensions',{}) and not known_fence_topology(f['extensions'][FENCE_TOPOLOGY_KEY]) for f in self.data.get('fences',{}).values())
        if not self.read_only:
            self.read_only=any(f.get('shared',{}).get('version','1.0.0') not in ('1.0.0','1.1.0') for f in self.data.get('fences',{}).values())
        if not self.read_only:
            terrains=[g.get('template',g) for g in self.data['grounds'].values()]
            self.read_only=any(g.get('kind')=='TERRAIN' and (g.get('surface_version',1) not in (1,2,3,4) or (g.get('surface_version',1)==4 and self.data['version'] not in (PROTECTED_SURFACE_VERSION,ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local)) for g in terrains)
        if not self.read_only:
            from building_creator.core.road_connections import known as known_road_connection
            self.read_only=any((v.get('kind')=='ROAD' or 'road_connection_version' in v) and (not known_road_connection(v) or (self.data['version'] not in (ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local)) for v in self.data.get('connections',{}).values())
        if not self.read_only:
            from building_creator.application.commands.vegetation_resources import NORMAL_ENCODING
            key='org.buildingcreator.ground.normal_encoding'
            for ground in self.data.get('grounds',{}).values():
                mesh=ground.get('mesh',{})
                if key not in mesh:continue
                encoding=mesh[key]
                if (self.data['version'] not in (EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local) or not isinstance(encoding,dict) or encoding.get('encoding')!=NORMAL_ENCODING:
                    self.read_only=True;break
        if not self.read_only:
            from building_creator.core.water_network import known as known_water
            water=[v for category in ('water_nodes','water_edges') for v in self.data.get(category,{}).values()]
            self.read_only=bool(water) and ((self.data['version'] not in (WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local) or any(not known_water(v) for v in water))
        if not self.read_only:
            from building_creator.core.bridges import known as known_bridge
            self.read_only=bool(self.data.get('bridges')) and ((self.data['version'] not in (BRIDGE_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local) or any(not known_bridge(v) for v in self.data['bridges'].values()))
        if not self.read_only and self.data.get('coasts'):
            from building_creator.core.coasts import known as known_coast
            self.read_only=(self.data['version'] not in (COAST_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local) or any(not known_coast(v) for v in self.data['coasts'].values())
        if not self.read_only:
            from building_creator.core.cultivation import KEY as CULTIVATION_KEY,known as known_cultivation
            self.read_only=any(CULTIVATION_KEY in p.get('extensions',{}) and not known_cultivation(p['extensions'][CULTIVATION_KEY]) for p in self.data.get('parcels',{}).values())
        if not self.read_only:
            from building_creator.core.cultivation_use import KEY as CULTIVATION_HISTORY,known as known_history
            self.read_only=any(CULTIVATION_HISTORY in p.get('extensions',{}) and not known_history(p['extensions'][CULTIVATION_HISTORY]) for p in self.data.get('parcels',{}).values())
        if not self.read_only:
            self.validate()

    @property
    def building_id(self):
        return self.data['environment_id']

    @property
    def hash(self):
        return hashlib.sha256(self.dumps().encode('utf8')).hexdigest()

    def dumps(self):
        if not self.read_only and any('org.buildingcreator.vegetation_asset_resources' in s.get('extensions',{}) for s in self.data.get('vegetation',{}).values()):
            from building_creator.application.commands.vegetation_resources import environment_json
            return environment_json(self.data)
        return canonical_json(self.data)

    def to_dict(self):
        return deepcopy(self.data)

    @classmethod
    def loads(cls, text):
        def unique(items):
            result = {}
            for key, value in items:
                if key in result:
                    raise ValueError('Duplicate environment key: ' + key)
                result[key] = value
            return result
        return cls(json.loads(text, object_pairs_hook=unique))

    def edited(self, change):
        if self.read_only:
            raise ValueError('지원하지 않는 환경 문서 버전입니다. 원본을 유지합니다.')
        value = self.to_dict()
        change(value)
        if value == self.data:
            return self
        value['revision'] += 1
        return EnvironmentDocument(value)

    def validate(self):
        # Cache only an exact JSON value/type tree, never a mutable document or
        # native observation. Float1.0/int1 and tuple/list cannot share proof.
        raw=None
        if _plain_json(self.data):
            try:raw=json.dumps(self.data,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
            except (TypeError,ValueError):pass  # Original validator owns errors.
        key=(self._local,raw)
        with _validation_receipt_lock:
            if raw is not None and key in _validation_receipts:
                _validation_receipts.move_to_end(key);return
        self._validate()
        if raw is not None and len(raw.encode('utf8'))<=2*1024**2:
            with _validation_receipt_lock:
                _validation_receipts[key]=True
                while len(_validation_receipts)>4:_validation_receipts.popitem(last=False)

    def _validate(self):
        self.dumps()  # Reject NaN/Inf, including unknown extension payloads.
        validate_id(self.building_id, 'env')
        if type(self.data['revision']) is not int or self.data['revision'] < 0:
            raise ValueError('Invalid environment revision')
        if self.data['expression'] not in ('ANIME', 'REALISTIC'):
            raise ValueError('Unsupported environment expression')
        if self.data['version'] in (VILLAGE_VERSION,GROUND_VERSION,APPLICATION_VERSION,REGION_VERSION,PARCEL_VERSION,VEGETATION_VERSION,ROAD_VERSION,JUNCTION_VERSION,NETWORK_VERSION,FENCE_VERSION,SHARED_FENCE_VERSION,MOVEMENT_VERSION,RECONNECT_VERSION,YARD_VERSION,ACCESS_VERSION,FACILITY_VERSION,FACILITY_SURFACE_VERSION,ROAD_CROSSING_VERSION,ROAD_SIGN_VERSION,UTILITY_VERSION,GROUND_RESOURCE_VERSION,LANE_VERSION,CURVE_VERSION,FENCE_TOPOLOGY_VERSION,YARD_COLLECTION_VERSION,FENCE_SEAM_VERSION,SHARED_BOUNDARY_SPAN_VERSION,PROTECTED_SURFACE_VERSION,ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local:
            from building_creator.core.frames import validate, resolve
            for fid, frame in self.data['frames'].items():
                validate_id(fid,'frame');validate(frame)
            for vid,village in self.data['villages'].items():
                validate_id(vid,'vlg');resolve(self.data['frames'],village['frame_id'])
                if self.data['frames'][village['frame_id']]['owner_id'] != vid:
                    raise ValueError('Village frame ownership mismatch')
            for category in ('grounds','regions','roads','sites','water_nodes','water_edges','parcels','facilities','vegetation','fences','bridges','coasts'):
                for key,item in self.data.get(category,{}).items():
                    owner=item.get('owner_id')
                    if owner != self.building_id and owner not in self.data['villages']:
                        raise ValueError('Missing environment owner: '+category+'/'+key)
                    frame=resolve(self.data['frames'],item.get('frame_id'))
                    if frame['owner_id'] != owner:
                        raise ValueError('Environment owner/frame mismatch: '+key)
                    if item.get('ground_id'):
                        ground=self.data['grounds'].get(item['ground_id'])
                        if not ground or ground['frame_id']!=item['frame_id']:
                            raise ValueError('Cross-frame ground requires an explicit connection: '+key)
        for gid, ground in self.data['grounds'].items():
            validate_id(gid, 'gnd')
            if ground['kind'] not in (('TERRAIN','EXTERNAL','MESH','LINK') if self.data['version'] in (GROUND_VERSION,APPLICATION_VERSION,REGION_VERSION,PARCEL_VERSION,VEGETATION_VERSION,ROAD_VERSION,JUNCTION_VERSION,NETWORK_VERSION,FENCE_VERSION,SHARED_FENCE_VERSION,MOVEMENT_VERSION,RECONNECT_VERSION,YARD_VERSION,ACCESS_VERSION,FACILITY_VERSION,FACILITY_SURFACE_VERSION,ROAD_CROSSING_VERSION,ROAD_SIGN_VERSION,UTILITY_VERSION,GROUND_RESOURCE_VERSION,LANE_VERSION,CURVE_VERSION,FENCE_TOPOLOGY_VERSION,YARD_COLLECTION_VERSION,FENCE_SEAM_VERSION,SHARED_BOUNDARY_SPAN_VERSION,PROTECTED_SURFACE_VERSION,ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') or self._local else ('TERRAIN','EXTERNAL')):
                raise ValueError('Unknown ground ownership')
            bounds = ground['bounds']
            if len(bounds) != 4 or bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
                raise ValueError('Invalid ground bounds')
            if ground['kind'] == 'EXTERNAL' and not ground.get('object_id'):
                raise ValueError('External ground requires a stable object reference')
            if ground['kind']=='EXTERNAL' and self.data['version'] in (VILLAGE_VERSION,GROUND_VERSION,APPLICATION_VERSION,REGION_VERSION,PARCEL_VERSION,VEGETATION_VERSION,ROAD_VERSION,JUNCTION_VERSION,NETWORK_VERSION,FENCE_VERSION,SHARED_FENCE_VERSION,MOVEMENT_VERSION,RECONNECT_VERSION,YARD_VERSION,ACCESS_VERSION,FACILITY_VERSION,FACILITY_SURFACE_VERSION,ROAD_CROSSING_VERSION,ROAD_SIGN_VERSION,UTILITY_VERSION,GROUND_RESOURCE_VERSION,LANE_VERSION,CURVE_VERSION,FENCE_TOPOLOGY_VERSION,YARD_COLLECTION_VERSION,FENCE_SEAM_VERSION,SHARED_BOUNDARY_SPAN_VERSION,PROTECTED_SURFACE_VERSION,ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):
                frame=self.data['frames'][ground['frame_id']]
                if ground['owner_id']!=self.building_id or frame['origin']!=[0,0,0] or frame['yaw']!=0:
                    raise ValueError('외부 지면은 원래 월드 좌표계의 장면 소유 참조로 유지해야 합니다.')
            if ground['kind'] == 'TERRAIN':
                if not .25 <= ground['cell_size'] <= 8 or not 4 <= ground['tile_cells'] <= 64:
                    raise ValueError('Unsupported terrain resolution')
            if ground['kind']=='MESH':
                from building_creator.core.ground_surface import validate_mesh
                validate_mesh(ground['mesh'])
                if 'org.buildingcreator.ground.normal_encoding' in ground['mesh'] and self.data['version'] not in (EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local:
                    raise ValueError('정확한 지면 법선에는 Environment 1.31 전환이 필요합니다.')
                if ground.get('mesh_hash')!=digest(ground['mesh']):raise ValueError('Ground mesh checksum mismatch')
                from building_creator.application.commands.ground_resources import KEY,validate
                resources=ground.get('extensions',{}).get(KEY)
                if resources is not None:
                    if self.data['version'] not in (GROUND_RESOURCE_VERSION,LANE_VERSION,CURVE_VERSION,FENCE_TOPOLOGY_VERSION,YARD_COLLECTION_VERSION,FENCE_SEAM_VERSION,SHARED_BOUNDARY_SPAN_VERSION,PROTECTED_SURFACE_VERSION,ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local:raise ValueError('Copied ground resources require explicit Environment1.21')
                    validate(resources,ground['material_refs'])
                    from building_creator.validation.plans import validate_mesh_layers
                    validate_mesh_layers(ground['mesh'])
            if ground['kind']=='LINK':
                target=self.data['grounds'].get(ground.get('target_ground_id')) if not self._local else ground.get('target_projection')
                if not target or target['kind']=='LINK' or ground.get('target_ground_id')==gid:raise ValueError('지면 연결 참조가 끊어졌거나 순환합니다.')
                if not ground.get('surface_evidence'):raise ValueError('실측 지면 확인이 필요합니다.')
            if ground.get('applications'):
                if self.data['version'] not in (APPLICATION_VERSION,REGION_VERSION,PARCEL_VERSION,VEGETATION_VERSION,ROAD_VERSION,JUNCTION_VERSION,NETWORK_VERSION,FENCE_VERSION,SHARED_FENCE_VERSION,MOVEMENT_VERSION,RECONNECT_VERSION,YARD_VERSION,ACCESS_VERSION,FACILITY_VERSION,FACILITY_SURFACE_VERSION,ROAD_CROSSING_VERSION,ROAD_SIGN_VERSION,UTILITY_VERSION,GROUND_RESOURCE_VERSION,LANE_VERSION,CURVE_VERSION,FENCE_TOPOLOGY_VERSION,YARD_COLLECTION_VERSION,FENCE_SEAM_VERSION,SHARED_BOUNDARY_SPAN_VERSION,PROTECTED_SURFACE_VERSION,ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not self._local:raise ValueError('지형 적용에는 명시적인 Environment 1.3 전환이 필요합니다.')
                if ground['kind'] not in ('MESH','TERRAIN'):raise ValueError('외부·별칭 지면은 편집 대상이 아닙니다.')
                for source_id,app in ground['applications'].items():
                    if not .5<=app['blend']<=100 or len(app['bounds'])!=4 or app['source']['ground']['kind']!='TERRAIN' or app['source']['ground'].get('applications'):
                        raise ValueError('Invalid terrain application')
                    if not self._local:
                        source=self.data['grounds'].get(source_id)
                        if not source or source['kind']!='LINK' or source.get('application_target')!=gid or source['target_ground_id']!=gid or source['owner_id']!=app['owner_id']:
                            raise ValueError('지형 적용의 소유권·참조가 일치하지 않습니다.')
                        if app['target_frame']!=self.data['frames'][ground['frame_id']] or app['source_frame']!=self.data['frames'][source['frame_id']]:raise ValueError('적용된 지형 좌표계는 연결을 함께 편집해야 합니다.')
        from building_creator.core.regions import validate as validate_regions
        validate_regions(self)
        from building_creator.core.road_lanes import validate_document as validate_lanes
        validate_lanes(self)
        from building_creator.core.road_curves import validate_document as validate_curves
        validate_curves(self)
        from building_creator.core.roads import validate_document as validate_roads
        validate_roads(self)
        from building_creator.core.road_junctions import validate as validate_junctions
        validate_junctions(self)
        if not self._local:
            from building_creator.core.road_connections import validate as validate_road_connections
            validate_road_connections(self.data)
        from building_creator.core.road_crossings import validate as validate_crossings
        validate_crossings(self)
        from building_creator.core.parcels import validate as validate_parcels
        validate_parcels(self)
        from building_creator.core.cultivation import validate as validate_cultivation
        validate_cultivation(self)
        from building_creator.core.fences import validate as validate_fences
        validate_fences(self)
        from building_creator.core.fence_topology import validate as validate_fence_topology
        validate_fence_topology(self)
        from building_creator.core.yards import validate as validate_yards
        validate_yards(self)
        from building_creator.core.access import validate_document as validate_access
        validate_access(self)
        from building_creator.core.access_surface import validate_document as validate_access_surface
        validate_access_surface(self)
        from building_creator.core.facilities import validate as validate_facilities
        validate_facilities(self)
        from building_creator.core.utility_connections import validate as validate_utilities
        validate_utilities(self)
        from building_creator.core.industrial_clearance import validate_document as validate_industrial_clearance
        validate_industrial_clearance(self)
        for sid, site in self.data['sites'].items():
            validate_id(sid, 'site')
            if 'access_terrain_start' in site:
                if (not self._local and self.data['version'] not in ('1.13.0','1.14.0','1.15.0','1.16.0','1.17.0','1.18.0','1.19.0','1.20.0','1.21.0','1.22.0','1.23.0','1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0')) or type(site['access_terrain_start']) is not int or not 0<=site['access_terrain_start']<=len(site.get('access',[]))-2:raise ValueError('진입로 지면 영향 구간은 Environment 1.13의 유효한 경로 인덱스여야 합니다: '+sid)
            if site['ground_id'] not in self.data['grounds'] or len(site['polygon']) < 3:
                raise ValueError('Site ground/polygon is missing')
            if site.get('blend', 0) < 0:
                raise ValueError('Negative site transition distance')
            bounds = self.data['grounds'][site['ground_id']]['bounds']
            if not all(contains(bounds, *p[:2]) for p in site['polygon']):
                raise ValueError('대지가 지면 범위를 벗어납니다. 환경 확장 또는 다른 지면 연결을 선택하세요.')
        for road in self.data['roads'].values():
            if road['ground_id'] not in self.data['grounds'] or len(road['points']) < 2:
                raise ValueError('Road requires a ground and two control points')
            if road['width'] <= 0 or road.get('sidewalk', 0) < 0:
                raise ValueError('Invalid road width')
            if road.get('traffic', 'RIGHT') not in ('RIGHT', 'LEFT'):
                raise ValueError('Unknown traffic convention')
            if any(math.dist(a[:2], b[:2]) < .01 for a, b in zip(road['points'], road['points'][1:])):
                raise ValueError('Road has a zero-length segment')
        for stroke in self.data['strokes']:
            if stroke['ground_id'] not in self.data['grounds'] or stroke['radius'] <= 0:
                raise ValueError('Invalid terrain brush stroke')
            if self.data['grounds'][stroke['ground_id']]['kind'] in ('EXTERNAL','LINK'):
                raise ValueError('외부 지면은 읽기 전용입니다. 편집 가능한 복사본으로 가져오세요.')
        for vegetation_gid,settings in self.data['vegetation'].items():
            if 'layout_hash' in settings and settings['layout_hash']!=digest(settings.get('frozen_points')):
                raise ValueError('저장된 식생 배치 해시가 일치하지 않습니다. 원본을 유지합니다.')
            from building_creator.core.vegetation import validate
            validate(settings)
            from building_creator.application.commands.vegetation_resources import reference as resource_reference
            resource_reference(settings,vegetation_gid,self.data.get('villages',{}).get(settings.get('owner_id'),{}).get('expression',self.data['expression']))
        from building_creator.core.water_network import validate as validate_water
        validate_water(self.data,local=self._local)
        from building_creator.core.coasts import validate_document as validate_coasts
        validate_coasts(self)
        if self.data.get('bridges'):
            from building_creator.core.bridges import validate as validate_bridges
            validate_bridges(self.data,local=self._local)


def contains(bounds, x, y):
    return bounds[0]-1e-8 <= x <= bounds[2]+1e-8 and bounds[1]-1e-8 <= y <= bounds[3]+1e-8


def intersects(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def bounds_of(points, margin=0):
    return (min(p[0] for p in points)-margin, min(p[1] for p in points)-margin,
            max(p[0] for p in points)+margin, max(p[1] for p in points)+margin)


def segment_distance(x, y, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    t = max(0., min(1., ((x-a[0])*dx+(y-a[1])*dy)/max(1e-12, dx*dx+dy*dy)))
    return math.hypot(x-a[0]-t*dx, y-a[1]-t*dy), t


def polygon_distance(x, y, polygon):
    inside = False
    distance = float('inf')
    for a, b in zip(polygon, polygon[1:]+polygon[:1]):
        distance = min(distance, segment_distance(x, y, a, b)[0])
        if (a[1] > y) != (b[1] > y) and x < (b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:
            inside = not inside
    return -distance if inside else distance


def ground_choice(footprint, grounds, explicit=None):
    """Never infer absence of ground from absence of an environment document.

    Adapter supplies already screened ground candidates, including unmanaged meshes.
    The result is a decision, not permission to mutate or select a surface silently.
    """
    if explicit:
        candidate = next((g for g in grounds if g['object_id'] == explicit), None)
        if candidate is None:
            return {'action': 'RECONNECT', 'reason': '지정한 지면 참조가 없습니다.', 'candidates': []}
        if not all(contains(candidate['bounds'], *p[:2]) for p in footprint):
            return {'action': 'OUTSIDE', 'reason': '지정한 지면 범위를 벗어납니다.', 'candidates': [explicit]}
        return {'action': 'USE', 'candidates': [explicit]}
    choices = [g['object_id'] for g in grounds if all(contains(g['bounds'], *p[:2]) for p in footprint)]
    partial = [g['object_id'] for g in grounds if intersects(bounds_of(footprint), g['bounds'])]
    if not choices and partial:
        return {'action': 'OUTSIDE', 'reason': '기존 지면과 일부 겹칩니다. 확장 또는 다른 지면을 연결하세요.', 'candidates': partial}
    return {'action': 'CONNECT' if choices else 'CREATE', 'candidates': choices, 'margin': 3.}


def road_strips(road, extra=0):
    if road.get('surface_version',1)>=3:
        from building_creator.core.roads import strip_polygons
        yield from strip_polygons(road,extra)
        return
    half = road['width']/2 + road.get('sidewalk', 0) + extra
    for a, b in zip(road['points'], road['points'][1:]):
        length = math.dist(a[:2], b[:2])
        nx, ny = -(b[1]-a[1])/length*half, (b[0]-a[0])/length*half
        yield [(a[0]+nx, a[1]+ny), (a[0]-nx, a[1]-ny), (b[0]-nx, b[1]-ny), (b[0]+nx, b[1]+ny)]


def world_geometry(document):
    """Query projection only. Never persist this derived world-space view."""
    d=document.to_dict()
    if d['version'] not in (VILLAGE_VERSION,GROUND_VERSION,APPLICATION_VERSION,REGION_VERSION,PARCEL_VERSION,VEGETATION_VERSION,ROAD_VERSION,JUNCTION_VERSION,NETWORK_VERSION,FENCE_VERSION,SHARED_FENCE_VERSION,MOVEMENT_VERSION,RECONNECT_VERSION,YARD_VERSION,ACCESS_VERSION,FACILITY_VERSION,FACILITY_SURFACE_VERSION,ROAD_CROSSING_VERSION,ROAD_SIGN_VERSION,UTILITY_VERSION,GROUND_RESOURCE_VERSION,LANE_VERSION,CURVE_VERSION,FENCE_TOPOLOGY_VERSION,YARD_COLLECTION_VERSION,FENCE_SEAM_VERSION,SHARED_BOUNDARY_SPAN_VERSION,PROTECTED_SURFACE_VERSION,ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):return d
    from building_creator.core.frames import point,resolve
    for category in ('sites','roads','grounds'):
        for item in d[category].values():
            frame=resolve(d['frames'],item['frame_id'])
            if category=='roads':
                from building_creator.core.road_curves import reframe_handles
                reframe_handles(item,lambda p:point(frame,p))
            for key in ('polygon','points','access'):
                if key in item:item[key]=[point(frame,p) for p in item[key]]
            if category=='grounds':
                x0,y0,x1,y1=item['bounds']
                item['world_polygon']=[point(frame,p) for p in ((x0,y0),(x1,y0),(x1,y1),(x0,y1))]
                item['bounds']=list(bounds_of(item['world_polygon']))
    return d


def conflicts(document):
    """Explicit conflicts block a proposed commit; never resolve by moving a building."""
    d = document.data
    if d['version'] in (VILLAGE_VERSION,GROUND_VERSION,APPLICATION_VERSION,REGION_VERSION,PARCEL_VERSION,VEGETATION_VERSION,ROAD_VERSION,JUNCTION_VERSION,NETWORK_VERSION,FENCE_VERSION,SHARED_FENCE_VERSION,MOVEMENT_VERSION,RECONNECT_VERSION,YARD_VERSION,ACCESS_VERSION,FACILITY_VERSION,FACILITY_SURFACE_VERSION,ROAD_CROSSING_VERSION,ROAD_SIGN_VERSION,UTILITY_VERSION,GROUND_RESOURCE_VERSION,LANE_VERSION,CURVE_VERSION,FENCE_TOPOLOGY_VERSION,YARD_COLLECTION_VERSION,FENCE_SEAM_VERSION,SHARED_BOUNDARY_SPAN_VERSION,PROTECTED_SURFACE_VERSION,ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):
        from building_creator.core.frames import point, resolve
        d=deepcopy(d)
        for site in d['sites'].values():
            frame=resolve(d['frames'],site['frame_id'])
            site['polygon']=[point(frame,p) for p in site['polygon']]
        for road in d['roads'].values():
            frame=resolve(d['frames'],road['frame_id'])
            from building_creator.core.road_curves import reframe_handles
            reframe_handles(road,lambda p:point(frame,p))
            road['points']=[point(frame,p) for p in road['points']]
    result = []
    index=SpatialIndex()
    for sid,site in d['sites'].items():index.insert(sid,bounds_of(site['polygon']))
    for rid, road in d['roads'].items():
        from building_creator.core.road_curves import segments,evaluated
        query=evaluated(road)['points'] if segments(road) else road['points']
        nearby=set(index.query(bounds_of(query,road['width']/2+road.get('sidewalk',0))))
        for sid, site in d['sites'].items():
            if sid in nearby and (d['version'] in (VILLAGE_VERSION,GROUND_VERSION,APPLICATION_VERSION,REGION_VERSION,PARCEL_VERSION,VEGETATION_VERSION,ROAD_VERSION,JUNCTION_VERSION,NETWORK_VERSION,FENCE_VERSION,SHARED_FENCE_VERSION,MOVEMENT_VERSION,RECONNECT_VERSION,YARD_VERSION,ACCESS_VERSION,FACILITY_VERSION,FACILITY_SURFACE_VERSION,ROAD_CROSSING_VERSION,ROAD_SIGN_VERSION,UTILITY_VERSION,GROUND_RESOURCE_VERSION,LANE_VERSION,CURVE_VERSION,FENCE_TOPOLOGY_VERSION,YARD_COLLECTION_VERSION,FENCE_SEAM_VERSION,SHARED_BOUNDARY_SPAN_VERSION,PROTECTED_SURFACE_VERSION,ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') or road['ground_id'] == site['ground_id']) and any(overlaps(strip, site['polygon']) for strip in road_strips(road)):
                result.append({'kind': 'ROAD_SITE', 'ids': [rid, sid], 'position': site['polygon'][0][:2],
                               'reason': '도로·보도와 보호된 대지가 겹칩니다.',
                               'actions': ['EDIT_ROAD', 'EDIT_HEIGHT', 'MOVE_BUILDING', 'EDIT_ACCESS', 'CANCEL']})
    sites = list(d['sites'].items())
    for i, (sid, site) in enumerate(sites):
        nearby=set(index.query(bounds_of(site['polygon'])))
        for oid, other in sites[i+1:]:
            if oid in nearby and (d['version'] in (VILLAGE_VERSION,GROUND_VERSION,APPLICATION_VERSION,REGION_VERSION,PARCEL_VERSION,VEGETATION_VERSION,ROAD_VERSION,JUNCTION_VERSION,NETWORK_VERSION,FENCE_VERSION,SHARED_FENCE_VERSION,MOVEMENT_VERSION,RECONNECT_VERSION,YARD_VERSION,ACCESS_VERSION,FACILITY_VERSION,FACILITY_SURFACE_VERSION,ROAD_CROSSING_VERSION,ROAD_SIGN_VERSION,UTILITY_VERSION,GROUND_RESOURCE_VERSION,LANE_VERSION,CURVE_VERSION,FENCE_TOPOLOGY_VERSION,YARD_COLLECTION_VERSION,FENCE_SEAM_VERSION,SHARED_BOUNDARY_SPAN_VERSION,PROTECTED_SURFACE_VERSION,ROAD_CONNECTION_VERSION,VEGETATION_ASSET_VERSION,EXACT_GROUND_NORMAL_VERSION,CURVED_FRONTAGE_VERSION,FACILITY_ASSET_VERSION,FACILITY_ARCHIVE_VERSION,FENCE_ASSET_VERSION,FENCE_ARCHIVE_VERSION,WATER_VERSION,BRIDGE_VERSION,COAST_VERSION,CULTIVATION_VERSION,MIXED_LANDSCAPE_VERSION,'1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') or site['ground_id'] == other['ground_id']) and overlaps(site['polygon'], other['polygon']):
                result.append({'kind': 'SITE_SITE', 'ids': [sid, oid], 'position': site['polygon'][0][:2],
                               'reason': '보호된 대지가 겹칩니다.', 'actions': ['MOVE_BUILDING', 'CANCEL']})
    return result


def assert_editable(previous, desired):
    if previous is None:
        return
    for category in ('grounds', 'sites', 'roads','regions','parcels','fences','facilities','water_nodes','water_edges','bridges'):
        for key, item in previous.data.get(category,{}).items():
            new = desired.data.get(category,{}).get(key)
            if item != new and (item.get('locked') or item.get('detached')):
                raise ValueError('보호된 항목을 먼저 명시적으로 해제하세요: ' + key)


class SpatialIndex:
    """Pure ID index. Queries never walk remote objects or retain Blender RNA."""
    def __init__(self, cell=16.):
        self.cell = cell
        self.buckets = {}
        self.items = {}

    def cells(self, bounds):
        for x in range(math.floor(bounds[0]/self.cell), math.floor(bounds[2]/self.cell)+1):
            for y in range(math.floor(bounds[1]/self.cell), math.floor(bounds[3]/self.cell)+1):
                yield x, y

    def insert(self, key, bounds):
        if key in self.items:
            self.remove(key)
        self.items[key] = tuple(bounds)
        for cell in self.cells(bounds):
            self.buckets.setdefault(cell, set()).add(key)

    def remove(self, key):
        for cell in self.cells(self.items.pop(key)):
            self.buckets[cell].discard(key)

    def query(self, bounds):
        candidates = set().union(*(self.buckets.get(c, set()) for c in self.cells(bounds)))
        return sorted(key for key in candidates if intersects(bounds, self.items[key]))
