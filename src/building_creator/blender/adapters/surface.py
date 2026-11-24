"""Procedural wall finishes; these explicitly require baking for engine textures."""
import math


class Graph:
    def __init__(self,tree):
        self.tree=tree

    def node(self,kind,label):
        n=self.tree.nodes.new(kind); n.label=label
        n.location=((len(self.tree.nodes)%9)*190,-(len(self.tree.nodes)//9)*220)
        return n

    def link(self,value,socket):
        if hasattr(value,'node'):
            self.tree.links.new(value,socket)
        else:
            socket.default_value=value

    def math(self,op,*values,label=''):
        n=self.node('ShaderNodeMath',label or op); n.operation=op
        for i,value in enumerate(values):
            self.link(value,n.inputs[i])
        return n.outputs[0]

    def mix(self,a,b,factor,op='MIX',label=''):
        n=self.node('ShaderNodeMixRGB',label or op); n.blend_type=op
        for socket,value in zip(n.inputs,(factor,a,b)):
            self.link(value,socket)
        return n.outputs[0]

    def vector(self,x,y,z=0):
        n=self.node('ShaderNodeCombineXYZ','Surface coordinates')
        for socket,value in zip(n.inputs,(x,y,z)):
            self.link(value,socket)
        return n.outputs[0]

    def scale(self,value,scale):
        n=self.node('ShaderNodeVectorMath','Physical module size'); n.operation='MULTIPLY'
        self.link(value,n.inputs[0]); n.inputs[1].default_value=scale
        return n.outputs[0]


def image_data(path,non_color=False):
    """Keep color and data channels separate even when they reference one file."""
    from pathlib import Path
    import bpy
    from building_creator.core.values import digest
    source=Path(bpy.path.abspath(path)).resolve()
    if not source.is_file():
        raise ValueError('Texture image is missing / 텍스처 파일 없음: '+str(source))
    stamp=source.stat()
    key=digest([str(source),stamp.st_size,stamp.st_mtime_ns,non_color])
    found=next((im for im in bpy.data.images if im.get('bc_surface_source')==key),None)
    if found is not None:
        return found
    from building_creator.blender.resource_ownership import created
    im=created('images',bpy.data.images.load(str(source),check_existing=False))
    im.colorspace_settings.name='Non-Color' if non_color else 'sRGB'
    im['bc_surface_source']=key
    return im


def coordinates(g,p,force_uv=False):
    """Metre UVs or normal-directed local projections; true triplanar blending."""
    tex=g.node('ShaderNodeTexCoord','BC Surface: metre coordinates')
    mapping='UV' if force_uv else p.get('material.mapping','OBJECT')
    if mapping=='UV':
        uv=g.node('ShaderNodeUVMap','Authored surface UV'); uv.uv_map='BC Surface'
        return [(uv.outputs['UV'],1.)]
    source=tex.outputs['Generated' if mapping=='GENERATED' else 'Object']
    xyz=g.node('ShaderNodeSeparateXYZ','Object axes'); g.link(source,xyz.inputs[0])
    x,y,z=xyz.outputs
    normals=g.node('ShaderNodeSeparateXYZ','Projection normal'); g.link(tex.outputs['Normal'],normals.inputs[0])
    nx,ny,nz=[g.math('ABSOLUTE',v) for v in normals.outputs]
    planes=[g.vector(y,z),g.vector(x,z),g.vector(x,y)]
    if mapping=='TRIPLANAR':
        weights=[g.math('POWER',v,8) for v in (nx,ny,nz)]
        total=g.math('MAXIMUM',g.math('ADD',g.math('ADD',*weights[:2]),weights[2]),.00001)
        return [(plane,g.math('DIVIDE',weight,total)) for plane,weight in zip(planes,weights)]
    xmajor=g.math('MULTIPLY',g.math('GREATER_THAN',nx,ny),g.math('GREATER_THAN',nx,nz))
    zmajor=g.math('MULTIPLY',g.math('GREATER_THAN',nz,nx),g.math('GREATER_THAN',nz,ny))
    return [(g.mix(g.mix(planes[1],planes[0],xmajor),planes[2],zmajor),1.)]


def layered_surface(material,shader,p,color):
    from building_creator.generators.surfaces import validate_surface
    validate_surface(p)
    material['bc_surface_version']=2
    g=Graph(material.node_tree)
    pattern=p.get('material.wall_texture','SMOOTH')
    width,height=p.get('material.texture_width',.6),p.get('material.texture_height',.24)
    contrast=p.get('material.texture_contrast',.65)
    variation=p.get('material.texture_variation',.22)
    relief=p.get('material.texture_relief',.008)
    image_mode=pattern in ('IMAGE','TRIM')
    sources=coordinates(g,p,force_uv=image_mode)

    def rotate(vector):
        n=g.node('ShaderNodeVectorRotate','Pattern rotation'); n.rotation_type='AXIS_ANGLE'
        n.inputs['Axis'].default_value=(0,0,1)
        n.inputs['Angle'].default_value=math.radians(p.get('material.texture_rotation',0))
        g.link(vector,n.inputs['Vector'])
        return n.outputs['Vector']

    def sample_image(key,vector,data=False):
        n=g.node('ShaderNodeTexImage',key.replace('material.texture_',''))
        n.image=image_data(p[key],data)
        g.link(vector,n.inputs['Vector'])
        return n.outputs['Color']

    def pattern_channels(vector):
        vector=rotate(vector)
        tile=g.scale(vector,(1/width,1/height,1))
        if image_mode:
            if pattern=='TRIM':
                split=g.node('ShaderNodeSeparateXYZ','Repeat inside strip'); g.link(tile,split.inputs[0])
                row=g.node('ShaderNodeAttribute','Per-face trim strip'); row.attribute_name='bc_trim_row'
                count=p.get('material.trim_rows',6); padding=p.get('material.trim_padding',.004)
                u=g.math('ADD',padding,g.math('MULTIPLY',g.math('FRACT',split.outputs['X']),1-2*padding))
                v=g.math('ADD',g.math('ADD',g.math('DIVIDE',row.outputs['Fac'],count),padding),
                         g.math('MULTIPLY',g.math('FRACT',split.outputs['Y']),1/count-2*padding))
                tile=g.vector(u,v)
            base=sample_image('material.texture_color_image',tile)
            rough=sample_image('material.texture_roughness_image',tile,True) if p.get('material.texture_roughness_image') else None
            h=sample_image('material.texture_height_image',tile,True) if p.get('material.texture_height_image') else None
            normal=None
            if p.get('material.texture_normal_image'):
                n=g.node('ShaderNodeNormalMap','Tangent normal'); n.uv_map='BC Surface'
                n.inputs['Strength'].default_value=p.get('material.texture_normal_strength',1.)
                g.link(sample_image('material.texture_normal_image',tile,True),n.inputs['Color'])
                normal=n.outputs['Normal']
            return base,h,rough,normal
        noise=g.node('ShaderNodeTexNoise','Large surface color variation')
        noise.inputs['Scale'].default_value=1.8; noise.inputs['Detail'].default_value=2
        g.link(tile,noise.inputs['Vector'])
        grain=g.node('ShaderNodeTexNoise','Fine surface grain')
        grain.inputs['Scale'].default_value=65 if pattern=='PLASTER' else 34
        grain.inputs['Detail'].default_value=2
        g.link(tile,grain.inputs['Vector'])
        h=grain.outputs['Fac']
        if pattern in ('BRICK','TILE','STONE'):
            brick=g.node('ShaderNodeTexBrick','Physical masonry courses')
            brick.inputs['Scale'].default_value=1
            brick.inputs['Brick Width'].default_value=1
            brick.inputs['Row Height'].default_value=height/width
            brick.inputs['Mortar Size'].default_value=p.get('material.texture_grout',.012)/width
            brick.inputs['Mortar Smooth'].default_value=.01
            brick.inputs['Color1'].default_value=(1-variation*.6,)*3+(1,)
            brick.inputs['Color2'].default_value=(1,1,1,1)
            brick.inputs['Mortar'].default_value=(.22,.23,.24,1)
            brick.offset=0 if pattern=='TILE' else (.35 if pattern=='STONE' else .5)
            g.link(g.scale(vector,(1/width,1/width,1)),brick.inputs['Vector'])
            h=g.math('SUBTRACT',1,brick.outputs['Fac'],label='Raised units; recessed mortar')
            base=g.mix(color,brick.outputs['Color'],contrast,'MULTIPLY','Masonry color contrast')
            if pattern=='STONE':
                h=g.math('ADD',h,g.math('MULTIPLY',grain.outputs['Fac'],.3))
        elif pattern=='WOOD':
            wood=g.node('ShaderNodeTexNoise','Long wood fibres')
            wood.inputs['Scale'].default_value=4; wood.inputs['Detail'].default_value=3
            g.link(g.scale(tile,(2.4,.09,1)),wood.inputs['Vector'])
            bands=g.node('ShaderNodeTexWave','Plank grain'); bands.bands_direction='X'
            bands.inputs['Scale'].default_value=3; bands.inputs['Distortion'].default_value=7
            bands.inputs['Detail Scale'].default_value=1.4
            g.link(g.scale(tile,(1,.12,1)),bands.inputs['Vector'])
            h=g.math('ADD',g.math('MULTIPLY',wood.outputs['Fac'],.7),g.math('MULTIPLY',bands.outputs['Fac'],.3))
            base=g.mix(color,h,contrast*.75,'MULTIPLY','Wood tint')
        else:
            base=g.mix(color,noise.outputs['Fac'],contrast*.45,'MULTIPLY','Plaster / concrete color')
            if pattern=='CONCRETE':
                pores=g.node('ShaderNodeTexVoronoi','Concrete pores'); pores.inputs['Scale'].default_value=90
                g.link(tile,pores.inputs['Vector'])
                h=g.math('SUBTRACT',h,g.math('LESS_THAN',pores.outputs['Distance'],.12))
            if pattern=='SMOOTH':
                h=None; base=color
        base=g.mix(base,noise.outputs['Fac'],variation*.3,'MULTIPLY','Broad color breakup')
        return base,h,None,None

    results=[(pattern_channels(vector),weight) for vector,weight in sources]
    def blend(channel):
        if results[0][0][channel] is None:
            return None
        if len(results)==1:
            return results[0][0][channel]
        values=[g.mix((0,0,0,1),channels[channel],weight) for channels,weight in results]
        return g.mix(g.mix(values[0],values[1],1,'ADD'),values[2],1,'ADD')
    base,h,rough,normal=[blend(i) for i in range(4)]
    if not image_mode:
        old=next(iter(shader.inputs['Base Color'].links),None)
        if old:
            # Existing weathering remains a separate multiplicative layer.
            base=g.mix(base,old.from_socket,min(1,p.get('aging.strength',0))*.4,'MULTIPLY','Weathering layer')
    g.link(base,shader.inputs['Base Color'])
    if rough is not None:
        g.link(rough,shader.inputs['Roughness'])
    if normal is None:
        old=next(iter(shader.inputs['Normal'].links),None)
        normal=old.from_socket if old else None
    if h is not None and relief>0:
        bump=g.node('ShaderNodeBump','Surface relief in metres')
        bump.inputs['Strength'].default_value=1.; bump.inputs['Distance'].default_value=relief
        g.link(h,bump.inputs['Height'])
        if normal is not None:
            g.link(normal,bump.inputs['Normal'])
        normal=bump.outputs['Normal']
    if normal is not None:
        g.link(normal,shader.inputs['Normal'])


def stylized_output(material,shader,p):
    """Separate color detail from banded illumination; PBR is still selectable."""
    mode=p.get('material.mode',p.get('material.style','HYBRID'))
    if mode!='NPR':
        return
    g=Graph(material.node_tree)
    color=next(iter(shader.inputs['Base Color'].links),None)
    color=color.from_socket if color else list(shader.inputs['Base Color'].default_value)
    normal=next(iter(shader.inputs['Normal'].links),None)
    if p.get('material.toon_lighting','ART')=='SCENE':
        diffuse=g.node('ShaderNodeBsdfDiffuse','White scene-light receiver (Eevee)')
        diffuse.inputs['Color'].default_value=(1,1,1,1)
        if normal:
            g.link(normal.from_socket,diffuse.inputs['Normal'])
        rgb=g.node('ShaderNodeShaderToRGB','Eevee scene illumination')
        g.link(diffuse.outputs[0],rgb.inputs[0])
        bw=g.node('ShaderNodeRGBToBW','Illumination'); g.link(rgb.outputs[0],bw.inputs[0])
        light=bw.outputs[0]
    else:
        geometry=g.node('ShaderNodeNewGeometry','Art lighting normal')
        dot=g.node('ShaderNodeVectorMath','Art lighting direction'); dot.operation='DOT_PRODUCT'
        g.link(normal.from_socket if normal else geometry.outputs['Normal'],dot.inputs[0])
        dot.inputs[1].default_value=(-.35,-.55,.76)
        light=g.math('ADD',g.math('MULTIPLY',dot.outputs['Value'],.5),.5)
    steps=p.get('material.toon_steps',3)
    ramp=g.node('ShaderNodeValToRGB','Shadow / midtone / highlight')
    ramp.color_ramp.interpolation='CONSTANT'
    while len(ramp.color_ramp.elements)>2:
        ramp.color_ramp.elements.remove(ramp.color_ramp.elements[-1])
    shadow=p.get('material.toon_shadow',.48)
    for i in range(steps):
        element=ramp.color_ramp.elements[i] if i<2 else ramp.color_ramp.elements.new(i/steps)
        element.position=i/steps
        value=shadow+(1-shadow)*i/(steps-1)
        element.color=(value*.94,value*.97,value,1)
    g.link(light,ramp.inputs[0])
    emission=g.node('ShaderNodeEmission','Texture × toon light')
    g.link(g.mix(color,ramp.outputs['Color'],1,'MULTIPLY'),emission.inputs['Color'])
    output=next(n for n in material.node_tree.nodes if n.type=='OUTPUT_MATERIAL')
    g.link(emission.outputs[0],output.inputs['Surface'])


def wall_texture(tree,shader,appearance,color):
    pattern=appearance['material.wall_texture']
    if pattern not in ('PLASTER','BRICK'):
        raise ValueError('Unknown wall surface finish')
    scale=appearance.get('material.texture_scale',6.)
    strength=appearance.get('material.texture_strength',.25)
    if (not isinstance(scale,(int,float)) or not math.isfinite(scale) or not .1<=scale<=100 or
            not isinstance(strength,(int,float)) or not math.isfinite(strength) or not 0<=strength<=1):
        raise ValueError('Invalid wall surface scale or strength')
    coords=tree.nodes.new('ShaderNodeTexCoord')
    texture=tree.nodes.new('ShaderNodeTexBrick' if pattern=='BRICK' else 'ShaderNodeTexNoise')
    texture.label='BC wall finish'
    texture.inputs['Scale'].default_value=scale
    mapping=appearance.get('material.mapping','OBJECT')
    # Generated UVs use metres on each major face, keeping brick courses upright.
    tree.links.new(coords.outputs['UV' if pattern=='BRICK' or mapping=='UV' else
                                 'Generated' if mapping=='GENERATED' else 'Object'],texture.inputs['Vector'])
    if pattern=='BRICK':
        texture.inputs['Color1'].default_value=(.85,.85,.85,1)
        texture.inputs['Color2'].default_value=(1,1,1,1)
        texture.inputs['Mortar'].default_value=(.38,.38,.38,1)
        texture.inputs['Mortar Size'].default_value=.025
    mix=tree.nodes.new('ShaderNodeMixRGB'); mix.blend_type='MULTIPLY'
    mix.inputs[0].default_value=strength
    old=next(iter(shader.inputs['Base Color'].links),None)
    if old:
        tree.links.new(old.from_socket,mix.inputs[1])
    else:
        mix.inputs[1].default_value=color
    tree.links.new(texture.outputs['Color' if pattern=='BRICK' else 'Fac'],mix.inputs[2])
    tree.links.new(mix.outputs[0],shader.inputs['Base Color'])
    bump=tree.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value=strength
    bump.inputs['Distance'].default_value=.025 if pattern=='BRICK' else .012
    old=next(iter(shader.inputs['Normal'].links),None)
    if old:
        tree.links.new(old.from_socket,bump.inputs['Normal'])
    tree.links.new(texture.outputs['Fac'],bump.inputs['Height'])
    tree.links.new(bump.outputs['Normal'],shader.inputs['Normal'])
