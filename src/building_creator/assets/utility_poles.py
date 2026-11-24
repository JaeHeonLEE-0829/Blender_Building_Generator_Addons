"""Fixed KR/JP utility poles, independent from architectural style.

These are bounded modeled asset profiles, not a claim of national electrical
certification. Connections must use the exact declared terminal ports.
"""
PROFILES={
 'POLE_KR':{'name':'한국 기반 시설 전신주','dimensions':[2.2,.9,10.0],'service':.75,'rule':'KR','power_z':9.25,'phase_x':[-.85,0,.85],'telecom':[0,.32,6.5]},
 'POLE_JP':{'name':'일본 기반 시설 전신주','dimensions':[1.8,1.,10.2],'service':.75,'rule':'JP','power_z':9.5,'phase_x':[-.65,0,.65],'telecom':[0,.35,6.85]},
}
CHANNELS=('PHASE_A','PHASE_B','PHASE_C','TELECOM')

def terminals(kind,*,clear_axis=False):
    p=PROFILES[kind]
    telecom=[.30 if p['rule']=='KR' else .28,0,p['telecom'][2]] if clear_axis else list(p['telecom'])
    return [{'channel':channel,'type':'UTILITY.POWER','position':[x,0,p['power_z']]} for channel,x in zip(CHANNELS[:3],p['phase_x'])]+[{'channel':'TELECOM','type':'UTILITY.TELECOM','position':telecom}]
