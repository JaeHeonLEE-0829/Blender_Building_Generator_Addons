"""Profile-specific entrance assemblies, in opening-local coordinates (-Y outside)."""
import math
from building_creator.generators.geometry import box, tube, combine


def entrance(width, height, frame, profile):
    if profile not in ('APARTMENT','HOUSE','FACTORY','TRADITIONAL','CUSTOM'):
        raise ValueError('Unknown entrance profile')
    if min(width,height)<=2*frame or frame<=0:
        raise ValueError('Entrance frame exceeds opening')
    # Keep every part inside the authored aperture, apart from shallow trim.
    w,h=width,height
    f=min(max(frame,.045),w*.14,h*.09)
    bottom,top=-h/2,h/2
    parts=[]
    def b(size,center,role='frame'):
        parts.append(box(size,center,role))
    for x in (-w/2+f/2,w/2-f/2):
        b((f,.32,h),(x,.025,0))
        b((f*.35,.035,h-.04),(x,-.153,0),'metal')
    b((w-2*f,.32,f),(0,.025,top-f/2))
    b((w-2*f,.42,.035),(0,-.025,bottom+.0175),'metal')
    inner=w-2*f
    if profile=='FACTORY':
        # Recessed sectional shutter, guide tracks, lintel, warning strips and pull.
        count=max(4,min(36,math.ceil((h-f)/.24)))
        for i in range(count):
            z=bottom+.04+(i+.5)*(h-f-.04)/count
            b((inner-.035,.07,(h-f-.04)/count-.012),(0,.065,z),'equipment')
            b((inner-.08,.018,.016),(0,.019,z-.06),'metal')
        for x in (-inner/2+.018,inner/2-.018):
            b((.035,.08,h-f),(x,-.04,-f/2),'metal')
            for i in range(max(2,int(h/.32))):
                b((f*.65,.018,.12),(x+(-f*.55 if x<0 else f*.55),-.17,bottom+.2+i*.32),
                  'accent' if i%2 else 'frame')
        b((inner*.24,.07,.045),(0,-.035,bottom+.65),'metal')
    else:
        transom=.24*h if profile in ('APARTMENT','CUSTOM') else .12*h
        leaf_top=top-f-transom
        leaf_bottom=bottom+.045
        leaf_h=leaf_top-leaf_bottom
        leaves=2 if w>=1.35 else 1
        leaf_w=inner/leaves
        rail=min(.065,leaf_w*.12,leaf_h*.08)
        b((inner,.16,rail),(0,-.025,leaf_top),'frame')
        b((inner-.02,.035,transom-rail),(0,.06,leaf_top+transom/2),'glass')
        for i in range(leaves):
            x=-inner/2+(i+.5)*leaf_w
            for side in (-1,1):
                b((rail,.12,leaf_h),(x+side*(leaf_w-rail)/2,-.015,(leaf_top+leaf_bottom)/2))
            for z in (leaf_bottom+rail/2,leaf_top-rail/2):
                b((leaf_w-2*rail,.12,rail),(x,-.015,z))
            cw=leaf_w-2*rail-.012
            ch=leaf_h-2*rail
            z=(leaf_top+leaf_bottom)/2
            if profile=='HOUSE':
                b((cw,.055,ch),(x,.045,z),'door')
                for t in (.29,.72):
                    panel_z=leaf_bottom+rail+t*ch
                    b((cw*.78,.018,ch*.32),(x,.005,panel_z),'bark')
                    b((cw*.65,.015,ch*.25),(x,-.013,panel_z),'door')
            elif profile=='TRADITIONAL':
                b((cw,.028,ch),(x,.065,z),'paper')
                for j in range(1,6):
                    b((cw,.045,.018),(x,.018,leaf_bottom+rail+ch*j/6),'door')
                for j in range(1,4):
                    b((.018,.045,ch),(x-cw/2+cw*j/4,.018,z),'door')
                b((cw,.07,ch*.22),(x,-.005,leaf_bottom+rail+ch*.11),'door')
            else:
                b((cw,.025,ch),(x,.04,z),'glass')
                b((cw,.085,ch*.13),(x,-.005,leaf_bottom+rail+ch*.065),'metal')
                b((cw,.012,.026),(x,-.035,leaf_bottom+ch*.57),'frosted')
            handle_x=x+(leaf_w*.32 if i==0 else -leaf_w*.32)
            hz=leaf_bottom+leaf_h*.52
            if profile=='TRADITIONAL':
                b((.045,.025,.14),(handle_x,-.055,hz),'metal')
            else:
                parts.append(tube([[handle_x,-.09,hz-.15],[handle_x,-.16,hz-.15],
                                   [handle_x,-.16,hz+.15],[handle_x,-.09,hz+.15]],.013,'metal',8))
                if profile=='HOUSE':
                    b((.05,.018,.14),(handle_x,-.04,hz),'metal')
    result=combine(parts)
    result['evidence']={'entrance_version':1,'entrance_profile':profile,'opening_class':'DOOR'}
    # A live bevel modifies the base mesh; no apply/bake is performed by generation.
    result['edge_bevel_m']=min(.006,f*.09)
    return result
