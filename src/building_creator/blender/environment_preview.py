"""Value-only edge conversion for actual environment blockout previews."""
from building_creator.core.frames import point
import math

def lines(g):
    kind=g['kind']
    if kind in ('ENV_EXTERNAL','ENV_GROUND_LINK'):
        x0,y0,x1,y1=g['bounds'];loop=[(x0,y0,.03),(x1,y0,.03),(x1,y1,.03),(x0,y1,.03)];pairs=zip(loop,loop[1:]+loop[:1])
    elif kind=='ENV_CURVE':
        # Wires are genuine native curves, not polygon faces. Preserve their
        # exact detailed points and frame in the visual plan of the full scene.
        pairs=zip(g['points'],g['points'][1:])
    elif kind=='ENV_LIGHT':
        x,y,z=g['position'];h=g['size']/2;c,s=math.cos(g['yaw']),math.sin(g['yaw'])
        loop=[[x+c*u-s*v,y+s*u+c*v,z] for u,v in ((-h,-h),(h,-h),(h,h),(-h,h))]
        pairs=zip(loop,loop[1:]+loop[:1])
    elif 'faces' in g and 'vertices' in g:
        pairs=((g['vertices'][i],g['vertices'][j]) for f in g['faces'] for i,j in zip(f,f[1:]+f[:1]))
    else:raise ValueError('미리보기에서 지원하지 않는 실제 환경 형상입니다: '+kind)
    return [point(g['frame'],p) if 'frame' in g else p for pair in pairs for p in pair]
