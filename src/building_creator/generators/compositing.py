"""Deterministic pure node graph: background -> VFX -> full-screen -> output.

Image sources and Blender node trees are resolved only by the adapter. All
intermediate node identities derive from the SceneLook ID and semantic role.
"""
from copy import deepcopy
import math

from building_creator.core.compositing import ROLES,active,effects,required_inputs,uses_exposure_response,validate
from building_creator.core.values import stable_id


class Graph:
    def __init__(self,owner,scope=None):self.owner=owner;self.scope=scope;self.nodes=[];self.links=[];self.ids=set()

    def node(self,key,kind,inputs=None,properties=None):
        identity=stable_id('cnode',self.owner,key if self.scope is None else self.scope+'/'+key)
        if identity in self.ids:raise ValueError('Duplicate compositing node role: '+key)
        self.ids.add(identity);self.nodes.append({'node_id':identity,'role':key,'type':kind,'properties':properties or {},'inputs':{}})
        for port,v in (inputs or {}).items():self.input(identity,port,v)
        return identity

    def input(self,node,port,value):
        if isinstance(value,tuple):self.links.append([*value,node,port])
        else:next(n for n in self.nodes if n['node_id']==node)['inputs'][port]=deepcopy(value)

    def math(self,key,op,a,b=None):
        n=self.node(key,'ShaderNodeMath',{'Value':a,**({'Value_001':b} if b is not None else {})},{'operation':op,'use_clamp':False});return n,'Value'

    def vector(self,key,op,a,b):
        n=self.node(key,'ShaderNodeVectorMath',{'Vector':a,'Vector_001':b},{'operation':op});return n,'Vector'

    def mix(self,key,a,b,factor):
        n=self.node(key,'ShaderNodeMix',{'A_Color':a,'B_Color':b,'Factor_Float':factor},{'data_type':'RGBA','blend_type':'MIX','clamp_factor':False,'clamp_result':False});return n,'Result_Color'

    def alpha(self,key,image,alpha):
        n=self.node(key,'CompositorNodeSetAlpha',{'Image':image,'Alpha':alpha,'Type':'Replace Alpha'});return n,'Image'

    def split(self,key,image):return self.node(key,'CompositorNodeSeparateColor',{'Image':image},{'mode':'RGB'})

    def premul(self,key,image,straight=False):
        n=self.node(key,'CompositorNodePremulKey',{'Image':image,'Type':'To Straight' if straight else 'To Premultiplied'});return n,'Image'

    def mapped(self,key,value,start,end):
        n=self.node(key,'ShaderNodeMapRange',{'Value':value,'From Min':start,'From Max':end,'To Min':0.,'To Max':1.},{'data_type':'FLOAT','clamp':True});return n,'Result'


def rgba(rgb):return [*rgb,1.]


def glow(graph,key,image,settings):
    if not settings['enabled'] or settings['strength']==0:return image
    n=graph.node(key+'/glare','CompositorNodeGlare',{'Image':image,'Type':'Bloom','Quality':'High','Highlights Threshold':settings['threshold'],'Highlights Smoothness':settings['smoothness'],'Strength':settings['strength'],'Size':settings['size'],'Tint':rgba(settings['color'])})
    # Glare is halo only. Adding the node's Image output would duplicate input.
    return graph.vector(key+'/halo-add','ADD',image,(n,'Glare'))


def correct(graph,key,image,settings,input_node,prefix):
    if not active(settings):return image
    color=settings['color'];source=graph.split(key+'/source-alpha',image);alpha=source,'Alpha';value=graph.premul(key+'/straight',image,True)
    if color['ev']!=0:
        n=graph.node(key+'/ev','CompositorNodeExposure',{'Image':value,'Exposure':color['ev']});value=n,'Image'
    if color['temperature']!=6500 or color['tint']!=10:
        n=graph.node(key+'/white-point','CompositorNodeColorBalance',{'Image':value,'Type':'White Point','Input Temperature':6500.,'Input Tint':10.,'Output Temperature':color['temperature'],'Output Tint':color['tint']});value=n,'Image'
    if color['contrast']!=0:
        n=graph.node(key+'/contrast','CompositorNodeBrightContrast',{'Image':value,'Contrast':color['contrast']});value=n,'Image'
    if color['saturation']!=1:
        n=graph.node(key+'/saturation','CompositorNodeHueSat',{'Image':value,'Saturation':color['saturation']});value=n,'Image'
    if color['shadows']!=[0.,0.,0.] or color['highlights']!=[1.,1.,1.]:
        luma_node=graph.node(key+'/luma','ShaderNodeVectorMath',{'Vector':value,'Vector_001':[.2126,.7152,.0722]},{'operation':'DOT_PRODUCT'});luma=graph.mapped(key+'/luma-range',(luma_node,'Value'),0.,1.)
        shadow=graph.math(key+'/shadow-inverse','SUBTRACT',1.,luma);shadow=graph.math(key+'/shadow-weight','MULTIPLY',shadow,shadow)
        dark=graph.node(key+'/shadow-color','ShaderNodeVectorMath',{'Vector':color['shadows'],'Scale':shadow},{'operation':'SCALE'})
        gain=graph.vector(key+'/highlight-gain','MULTIPLY',value,[v-1 for v in color['highlights']]);high=graph.math(key+'/highlight-weight','MULTIPLY',luma,luma)
        bright=graph.node(key+'/highlight-color','ShaderNodeVectorMath',{'Vector':gain,'Scale':high},{'operation':'SCALE'})
        value=graph.vector(key+'/shadows-add','ADD',value,(dark,'Vector'));value=graph.vector(key+'/highlights-add','ADD',value,(bright,'Vector'))
    fog=settings['fog'];depth=None
    if fog['enabled'] and fog['density']>0:
        depth=graph.math(key+'/finite-depth','MINIMUM',(input_node,prefix+'DEPTH'),1e6)
        ramp=graph.mapped(key+'/fog-range',depth,fog['start'],fog['end']);exponent=graph.math(key+'/fog-exponent','MULTIPLY',ramp,-fog['density']);exp=graph.math(key+'/fog-exp','EXPONENT',exponent)
        f=graph.math(key+'/fog-one-minus','SUBTRACT',1.,exp);f=graph.math(key+'/fog-normalized','DIVIDE',f,-math.expm1(-fog['density']))
        if not fog['include_sky']:f=graph.math(key+'/fog-visible','MULTIPLY',f,(input_node,prefix+'MASK'))
        value=graph.mix(key+'/fog-color',value,rgba(fog['color']),f)
        if fog['include_sky']:
            rest=graph.math(key+'/fog-alpha-rest','SUBTRACT',1.,alpha);fill=graph.math(key+'/fog-alpha-fill','MULTIPLY',rest,f);alpha=graph.math(key+'/fog-alpha','ADD',alpha,fill)
    o=settings['outline']
    if o['enabled']:
        if depth is None:depth=graph.math(key+'/finite-depth','MINIMUM',(input_node,prefix+'DEPTH'),1e6)
        edge=None
        if o['depth']:
            n=graph.node(key+'/depth-edge','CompositorNodeFilter',{'Image':depth,'Type':'Sobel'});edge=graph.math(key+'/depth-edge-scale','MULTIPLY',(n,'Image'),o['depth_scale'])
        if o['normal']:
            n=graph.node(key+'/normal-edge','CompositorNodeFilter',{'Image':(input_node,prefix+'NORMAL'),'Type':'Sobel'});normal=graph.math(key+'/normal-edge-scale','MULTIPLY',(n,'Image'),o['normal_scale'])
            edge=graph.math(key+'/edges-max','MAXIMUM',edge,normal) if edge else normal
        edge=graph.mapped(key+'/edge-clamp',edge,0.,1.)
        if o['thickness']>1:
            n=graph.node(key+'/thickness','CompositorNodeDilateErode',{'Mask':edge,'Size':o['thickness']-1,'Type':'Distance'});edge=n,'Mask'
        fade=graph.mapped(key+'/outline-range',depth,o['fade_start'],o['fade_end']);fade=graph.math(key+'/outline-fade','SUBTRACT',1.,fade)
        for suffix,factor in (('visibility',(input_node,prefix+'MASK')),('distance',fade),('strength',o['strength'])):edge=graph.math(key+'/outline-'+suffix,'MULTIPLY',edge,factor)
        value=graph.mix(key+'/outline-color',value,rgba(o['color']),edge)
    value=graph.alpha(key+'/color-alpha',value,alpha);value=graph.premul(key+'/premultiplied',value)
    p=settings['paint']
    if p['enabled'] and p['mix']>0:
        n=graph.node(key+'/kuwahara','CompositorNodeKuwahara',{'Image':value,'Size':p['radius'],'Type':'Anisotropic' if p['anisotropic'] else 'Classic','Uniformity':p['uniformity'],'Sharpness':p['sharpness'],'Eccentricity':p['eccentricity'],'High Precision':True})
        painted=graph.premul(key+'/paint-straight',(n,'Image'),True);painted=graph.alpha(key+'/paint-alpha',painted,alpha);painted=graph.premul(key+'/paint-premultiplied',painted)
        value=graph.mix(key+'/paint-mix',value,painted,p['mix'])
    value=glow(graph,key,value,settings['glow'])
    return graph.alpha(key+'/output-alpha',value,alpha)


def compile_graph(owner,config,*,_stage=None,_frame=None):
    validate(config)
    if _frame is None and config.get('composition_version')=='1.5.0' and config.get('capture',{}).get('sequence_frame'):
        _frame=config['capture']['sequence_frame']['frame']
    from building_creator.core.compositor_sequence import is_sequence,frame_config,frame_numbers
    if is_sequence(config):
        sequence=config['sequence'];frames=[{'frame':frame,'graph':compile_graph(owner,frame_config(config,frame),_frame=frame)} for frame in frame_numbers(sequence['start'],sequence['end'],sequence['step'])]
        return {'graph_version':'1.2.0','owner_id':owner,'realization':'CAPTURED_ASSETS_AND_SELECTED_FRAME_PIPELINE','frames':frames,'warnings':sorted({warning for row in frames for warning in row['graph']['warnings']}),'order':['FRAME_SELECTION','BACKGROUND','VFX_BODY_TRANSMISSION_EMISSION','PRESERVED_SOURCE_TAIL','GLOBAL','OUTPUT_COLOR_MANAGEMENT']}
    if config.get('prepared_tail') and _stage is None:
        before=deepcopy(config);before['global']=effects();after=deepcopy(config);after['mode']='COMBINED';after['background']=effects();after['vfx_glow']['enabled']=False
        pre=compile_graph(owner,before,_stage='PRE',_frame=_frame);post=compile_graph(owner,after,_stage='POST',_frame=_frame)
        return {'graph_version':'1.1.0','owner_id':owner,'stages':{'PRE':pre,'POST':post},'warnings':sorted(set(pre['warnings']+post['warnings'])),'order':['BACKGROUND','VFX_BODY_TRANSMISSION_EMISSION','PRESERVED_SOURCE_TAIL','GLOBAL','OUTPUT_COLOR_MANAGEMENT']}
    if not config['enabled']:raise ValueError('비활성 합성은 노드 그래프를 만들지 않습니다.')
    scope=_stage if _frame is None else 'FRAME/'+str(_frame)+('/'+_stage if _stage else '')
    graph=Graph(owner,scope);i=graph.node('inputs','NodeGroupInput');image=i,'FULL'
    if uses_exposure_response(config):
        # The extra scene-linear pass contains the selected exposure with the
        # actual VFX closures and visibility. Emission is already integrated.
        image = i, 'EXPOSED_FULL'
    elif config['mode']=='SEPARATED' and active(config['background']):
        corrected=correct(graph,'background',(i,'BACKGROUND'),config['background'],i,'BG_')
        delta=graph.vector('separation/background-delta','SUBTRACT',corrected,(i,'BACKGROUND'));transmitted=graph.vector('separation/transmitted-delta','MULTIPLY',delta,(i,'TRANSMITTANCE'));image=graph.vector('separation/full-plus-delta','ADD',image,transmitted)
        full=graph.split('separation/full-alpha',(i,'FULL'));alpha=full,'Alpha'
        if config['background']['fog']['enabled'] and config['background']['fog']['include_sky']:
            before=graph.split('separation/background-alpha',(i,'BACKGROUND'));after=graph.split('separation/corrected-alpha',corrected)
            delta_a=graph.math('separation/alpha-delta','SUBTRACT',(after,'Alpha'),(before,'Alpha'));denom=graph.math('separation/background-uncovered','SUBTRACT',1.,(before,'Alpha'));denom=graph.math('separation/alpha-denominator','MAXIMUM',denom,1e-8)
            uncovered=graph.math('separation/full-uncovered','SUBTRACT',1.,alpha);coverage=graph.math('separation/alpha-transmission','DIVIDE',uncovered,denom);extra=graph.math('separation/transmitted-alpha','MULTIPLY',delta_a,coverage);alpha=graph.math('separation/recomposed-alpha','ADD',alpha,extra)
        image=graph.alpha('separation/output-alpha',image,alpha)
    if config['vfx_glow']['enabled'] and config['vfx_glow']['strength']>0:
        halo=graph.node('vfx/glare','CompositorNodeGlare',{'Image':(i,'EMISSION'),'Type':'Bloom','Quality':'High','Highlights Threshold':config['vfx_glow']['threshold'],'Highlights Smoothness':config['vfx_glow']['smoothness'],'Strength':config['vfx_glow']['strength'],'Size':config['vfx_glow']['size'],'Tint':rgba(config['vfx_glow']['color'])})
        source=graph.split('vfx/source-alpha',image);image=graph.vector('vfx/halo-add','ADD',image,(halo,'Glare'));image=graph.alpha('vfx/output-alpha',image,(source,'Alpha'))
    image=correct(graph,'global',image,config['global'],i,'FULL_');graph.node('output','NodeGroupOutput',{'Image':image})
    roles=required_inputs(config)
    warnings=[]
    if config['external_glow'] and any(config[s]['glow']['enabled'] for s in ('background','global')) or config['external_glow'] and config['vfx_glow']['enabled']:warnings.append('EXTERNAL_AND_BC_GLOW')
    if config['global']['paint']['enabled']:warnings.append('GLOBAL_PAINT_AFFECTS_VFX')
    return {'graph_version':'1.0.0','owner_id':owner,'interface':[{'name':r,'type':'NodeSocketFloat' if r.endswith(('DEPTH','MASK')) else 'NodeSocketColor'} for r in (*ROLES,'EXPOSED_FULL') if r in roles],
            'nodes':graph.nodes,'links':graph.links,'warnings':warnings,'order':['BACKGROUND','VFX_BODY_TRANSMISSION_EMISSION','GLOBAL','OUTPUT_COLOR_MANAGEMENT']}
