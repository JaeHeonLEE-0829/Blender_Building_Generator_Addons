"""Actual tapered poles, arms, insulators, transformer and terminal hardware."""
import math
from building_creator.assets.utility_poles import PROFILES,terminals
from building_creator.generators.geometry import box,tube,combine

def geometry(kind,*,exposed_terminals=False,clear_axis=False):
    p=PROFILES[kind];parts=[];h=p['dimensions'][2];sides=24
    shaft_top=p['power_z']-.53 if exposed_terminals else h
    vertices=[[r*math.cos(i*math.tau/sides),r*math.sin(i*math.tau/sides),z] for r,z in ((.19 if p['rule']=='KR' else .18,0),(.12,shaft_top)) for i in range(sides)]
    parts.append({'vertices':vertices,'faces':[list(reversed(range(sides))),list(range(sides,sides*2))]+[[i,(i+1)%sides,(i+1)%sides+sides,i+sides] for i in range(sides)],'material':'facility_body'})
    arm=p['power_z']-.48;parts.append(box((p['dimensions'][0]-.12,.12,.10),(0,0,arm),'facility_metal'))
    for t in terminals(kind,clear_axis=clear_axis):
        x,y,z=t['position']
        if t['channel']=='TELECOM':
            parts.append(tube([[0,0,z],[x,y,z]],.027,'facility_metal',sides=12));parts.append(box((.13,.12,.13),(x,y if clear_axis else y-.025,z),'facility_dark'));continue
        parts.append(tube([[x,0,arm],[x,0,z]],.018,'facility_metal',sides=12))
        for k in range(5):
            level=arm+.08+k*.065;parts.append(tube([[x,0,level],[x,0,level+.033]],.06,'facility_label',sides=16))
        parts.append(tube([[x,0,z-.025],[x,0,z]],.034,'facility_dark',sides=12))
    transformer_z=7.45 if p['rule']=='KR' else 7.7
    for x in ((0,) if p['rule']=='KR' else (-.29,.29)):
        parts.append(tube([[x,.20,transformer_z],[x,.20,transformer_z+.65]],.17,'facility_metal',sides=24))
        parts.append(tube([[x,.20,transformer_z+.65],[x,.20,transformer_z+.70]],.185,'facility_dark',sides=24))
        parts.append(box((.12,.18,.08),(x,.12,transformer_z-.04),'facility_metal'))
        parts.append(tube([[x,.2,transformer_z+.7],[x,.2,transformer_z+.85]],.025,'facility_label',sides=12))
    for k in range(13):
        z=1.0+k*.45;x=.25 if k%2==0 else -.25
        parts.append(tube([[0,0,z],[x,0,z]],.014,'facility_metal',sides=8))
    parts.append(box((.13,.025,.27),(0,-.186,2.1),'facility_label'))
    return combine(parts)
