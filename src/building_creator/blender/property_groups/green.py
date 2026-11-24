import bpy
from building_creator.generators.green import FIELDS,DEFAULTS

LABELS={'path_width':'녹지 산책로 폭','grove_radius':'수목·수풀 군락 반경','tree_spacing':'군락 수목 간격','open_radius':'중앙 개방 잔디 반경','facility_spacing':'휴게 벤치 간격'}
# Invalid combinations are reported by the pure proposal; do not clamp silently.
PROPERTIES={'green_'+k:bpy.props.FloatProperty(name=LABELS[k],default=DEFAULTS[k],precision=2) for k in FIELDS}
