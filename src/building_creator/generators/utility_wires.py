"""Pure native-curve plans, exactly 32 segments per conductor."""
from building_creator.core.utility_connections import layout

def geometry(document,span):
    return [{'kind':'ENV_CURVE','curve_version':'1.0.0','points':c['points'],'radius':c['asset']['radius'],'segments':32,'materials':['facility_dark'],'wire_id':c['wire_id'],'span_id':span['span_id'],'channel':c['channel'],'asset_binding':dict(span['channels'][c['channel']]['asset_binding']),'frame':{'origin':c['frame']['origin'],'yaw':c['frame']['yaw']}} for c in layout(document,span)]
