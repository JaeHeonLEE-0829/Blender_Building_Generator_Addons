"""Editable procedural brush cards; no image download or material baking."""
import math


def brush_material(material,colors,grass=False):
    tree=material.node_tree
    tree.nodes.clear()
    nodes,links=tree.nodes,tree.links
    def node(kind,label):
        n=nodes.new(kind); n.label=label
        n.location=((len(nodes)%8)*180,-(len(nodes)//8)*190)
        return n
    def math_node(op,*values,label=''):
        n=node('ShaderNodeMath',label or op); n.operation=op
        for i,value in enumerate(values):
            if isinstance(value,(int,float)):
                n.inputs[i].default_value=value
            else:
                links.new(value,n.inputs[i])
        return n.outputs[0]
    uv=node('ShaderNodeTexCoord','Card UV')
    split=node('ShaderNodeSeparateXYZ','Brush coordinates')
    links.new(uv.outputs['UV'],split.inputs[0])
    x,y=split.outputs['X'],split.outputs['Y']
    noise=node('ShaderNodeTexNoise','Dry brush edge breakup')
    noise.inputs['Scale'].default_value=58
    noise.inputs['Detail'].default_value=2
    links.new(uv.outputs['UV'],noise.inputs['Vector'])
    rough=math_node('MULTIPLY',noise.outputs['Fac'],.055)
    masks=[]
    stamps=([(.2,.27,.032,.29,-.23),(.35,.39,.04,.41,-.14),
             (.5,.5,.037,.49,.02),(.64,.35,.035,.37,.16),(.78,.24,.03,.26,.3)]
            if grass else [(.29,.23,.083,.18,-.82),(.62,.23,.075,.19,.8),
                           (.22,.46,.07,.18,-1.02),(.66,.48,.085,.19,.95),
                           (.31,.7,.07,.18,-.66),(.6,.75,.065,.18,.48),
                           (.46,.86,.06,.13,-.06)])
    for cx,cy,rx,ry,angle in stamps:
        dx,dy=math_node('SUBTRACT',x,cx),math_node('SUBTRACT',y,cy)
        xx=math_node('ADD',math_node('MULTIPLY',dx,math.cos(angle)),math_node('MULTIPLY',dy,math.sin(angle)))
        yy=math_node('SUBTRACT',math_node('MULTIPLY',dy,math.cos(angle)),math_node('MULTIPLY',dx,math.sin(angle)))
        xx,yy=math_node('DIVIDE',xx,rx),math_node('DIVIDE',yy,ry)
        # A tapered lance, not an ellipse: pointed tips, asymmetry and fine teeth.
        bend=math_node('MULTIPLY',math_node('MULTIPLY',yy,yy),.13 if not grass else .2)
        across=math_node('ABSOLUTE',math_node('ADD',xx,bend))
        along=math_node('ABSOLUTE',yy)
        shape=math_node('ADD',across,math_node('POWER',along,1.35 if not grass else 1.05))
        teeth=math_node('MULTIPLY',math_node('SINE',math_node('MULTIPLY',yy,29)),.045 if not grass else .008)
        masks.append(math_node('LESS_THAN',math_node('ADD',math_node('ADD',shape,rough),teeth),1,label='Tapered serrated leaf'))
    mask=masks[0]
    for stamp in masks[1:]:
        mask=math_node('MAXIMUM',mask,stamp)
    geometry=node('ShaderNodeNewGeometry','Transferred canopy normals')
    dot=node('ShaderNodeVectorMath','Art-directed light direction'); dot.operation='DOT_PRODUCT'
    links.new(geometry.outputs['Normal'],dot.inputs[0]); dot.inputs[1].default_value=(-.4,-.55,.73)
    # A two-sided card must keep the emitter normal on its back face as well.
    # Otherwise Blender face-forwards the normal and every visible card becomes lit.
    facing=math_node('ADD',math_node('MULTIPLY',geometry.outputs['Backfacing'],-2),1)
    signed=math_node('MULTIPLY',dot.outputs['Value'],facing)
    lighting=math_node('ADD',math_node('MULTIPLY',signed,.5),.5)
    ramp=node('ShaderNodeValToRGB','Canopy shadow / midtone / light')
    ramp.color_ramp.interpolation='CONSTANT'
    ramp.color_ramp.elements[0].position=.28; ramp.color_ramp.elements[0].color=colors[0]
    ramp.color_ramp.elements[1].position=.72; ramp.color_ramp.elements[1].color=colors[2]
    ramp.color_ramp.elements.new(.5).color=colors[1]
    links.new(lighting,ramp.inputs[0])
    emission=node('ShaderNodeEmission','Painterly colour (Eevee / Cycles)')
    links.new(ramp.outputs['Color'],emission.inputs['Color'])
    transparent=node('ShaderNodeBsdfTransparent','Cutout')
    mix=node('ShaderNodeMixShader','Brush silhouette')
    links.new(mask,mix.inputs[0]); links.new(transparent.outputs[0],mix.inputs[1])
    links.new(emission.outputs[0],mix.inputs[2])
    output=node('ShaderNodeOutputMaterial','Surface')
    links.new(mix.outputs[0],output.inputs['Surface'])
    if hasattr(material,'surface_render_method'):
        choices={i.identifier for i in material.bl_rna.properties['surface_render_method'].enum_items}
        if 'DITHERED' in choices:
            material.surface_render_method='DITHERED'
    material.use_backface_culling=False
    material['bc_brush_card_version']=2
