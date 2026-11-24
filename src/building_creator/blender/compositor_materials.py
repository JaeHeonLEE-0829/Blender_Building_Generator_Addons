"""Read-only, instance-aware coverage inspection of native shader connections.

This is a capture precondition, not another material authority or a shader
compiler. Unknown opacity inputs are rejected; no shader is simplified or edited.
"""
import math


def port(node,identifier):
    result=next((socket for socket in node.inputs if socket.identifier==identifier),None)
    if result is None:raise ValueError('실제 재질 소켓 ID가 끊어졌습니다: '+node.name+' / '+identifier)
    return result


class _Surface:
    def __init__(self,material):self.material=material;self.active=set();self.done=set()

    def fail(self,reason,socket=None,context=()):
        path=' / '.join(n.name for n in context)
        if socket is not None:path+=(' / ' if path else '')+socket.node.name+' ['+socket.identifier+']'
        raise ValueError('배경 재질 '+self.material.name_full+' / '+path+': '+reason)

    def link(self,socket,context):
        links=list(socket.links)
        if len(links)>1 or any(not link.is_valid or link.is_muted for link in links):self.fail('무효·음소거·중복 연결은 추측으로 대체하지 않습니다.',socket,context)
        return links[0].from_socket if links else None

    def group_output(self,socket,context):
        node=socket.node;tree=node.node_tree
        if tree is None or tree.bl_idname!='ShaderNodeTree':self.fail('실제 Shader 그룹 참조가 끊어졌습니다.',socket,context)
        if tree in [n.node_tree for n in context]:self.fail('순환 Shader 그룹입니다.',socket,context)
        outputs=[n for n in tree.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output]
        if len(outputs)!=1:self.fail('활성 그룹 출력이 누락·중복됐습니다.',socket,context)
        selected=next((s for s in outputs[0].inputs if s.identifier==socket.identifier),None)
        if selected is None:self.fail('그룹 출력의 실제 소켓 ID가 끊어졌습니다.',socket,context)
        return selected,(*context,node)

    def group_input(self,socket,context):
        if not context or socket.node.id_data!=context[-1].node_tree:self.fail('그룹 입력의 실제 인스턴스가 없습니다.',socket,context)
        selected=next((s for s in context[-1].inputs if s.identifier==socket.identifier),None)
        if selected is None:self.fail('그룹 입력의 실제 소켓 ID가 끊어졌습니다.',socket,context)
        return selected,context[:-1]

    def bypass(self,socket,context):
        links=[link.from_socket for link in socket.node.internal_links if link.to_socket==socket]
        if len(links)!=1:self.fail('음소거 노드의 명시적 우회 연결이 없습니다.',socket,context)
        return links[0]

    def scalar(self,socket,context=()):
        key=('SCALAR',socket.as_pointer(),tuple(n.as_pointer() for n in context))
        if key in self.active:self.fail('순환 불투명도 연결입니다.',socket,context)
        self.active.add(key)
        try:
            if not socket.is_output:
                source=self.link(socket,context)
                if source is not None:return self.scalar(source,context)
                value=getattr(socket,'default_value',None)
                return float(value) if type(value) in (int,float,bool) and math.isfinite(value) else None
            node=socket.node
            if node.type=='REROUTE':return self.scalar(node.inputs[0],context)
            if node.mute:return self.scalar(self.bypass(socket,context),context)
            if node.type=='GROUP':
                selected,inside=self.group_output(socket,context);return self.scalar(selected,inside)
            if node.type=='GROUP_INPUT':
                selected,outside=self.group_input(socket,context);return self.scalar(selected,outside)
            if node.type=='VALUE':
                value=socket.default_value;return float(value) if math.isfinite(value) else None
            return None
        finally:self.active.remove(key)

    def shader(self,socket,context=()):
        key=('SHADER',socket.as_pointer(),tuple(n.as_pointer() for n in context))
        if key in self.active:self.fail('순환 Surface 연결입니다.',socket,context)
        if key in self.done:return
        self.active.add(key)
        try:
            if not socket.is_output:
                source=self.link(socket,context)
                if source is None:self.fail('실제 Surface 출력 연결이 비어 있습니다.',socket,context)
                self.shader(source,context);return
            node=socket.node
            if socket.type!='SHADER':self.fail('Surface의 소켓 자료형이 다릅니다.',socket,context)
            if node.type=='REROUTE':self.shader(node.inputs[0],context);return
            if node.mute:self.shader(self.bypass(socket,context),context);return
            if node.type=='GROUP':
                selected,inside=self.group_output(socket,context);self.shader(selected,inside);return
            if node.type=='GROUP_INPUT':
                selected,outside=self.group_input(socket,context);self.shader(selected,outside);return
            if node.type in ('BSDF_TRANSPARENT','BSDF_REFRACTION','BSDF_GLASS','HOLDOUT'):
                self.fail('투명/굴절·holdout 배경의 분리는 후속 구현입니다.',socket,context)
            if node.type=='MIX_SHADER':
                factor=self.scalar(node.inputs[0],context)
                branches=[node.inputs[1]] if factor==0. else [node.inputs[2]] if factor==1. else list(node.inputs)[1:3]
                for branch in branches:self.shader(branch,context)
                return
            if node.type=='ADD_SHADER':
                for branch in node.inputs:
                    if branch.type=='SHADER':self.shader(branch,context)
                return
            if node.type not in ('BSDF_PRINCIPLED','BSDF_DIFFUSE','BSDF_GLOSSY','BSDF_ANISOTROPIC','BSDF_TOON','BSDF_VELVET','BSDF_SHEEN','EMISSION','SUBSURFACE_SCATTERING','BSDF_HAIR','BSDF_HAIR_PRINCIPLED'):
                self.fail('이 Surface closure의 불투명도 검증이 필요합니다: '+node.bl_idname,socket,context)
            for name,expected in (('Weight',1.),('Alpha',1.),('Transmission Weight',0.)):
                selected=next((s for s in node.inputs if s.identifier==name),None)
                # Native closure Weight is an unavailable internal socket in
                # Blender 5.2 (default 0), not authored surface transparency.
                # Never mistake that renderer-owned default for alpha zero.
                if selected is not None and name=='Weight' and selected.is_unavailable:
                    if selected.is_linked:self.fail('사용 불가능한 내부 Weight 연결은 지원하지 않습니다.',selected,context)
                    continue
                if selected is None and node.type=='BSDF_PRINCIPLED' and name!='Weight':self.fail('Principled 소켓 ID가 끊어졌습니다: '+name,socket,context)
                if selected is not None and self.scalar(selected,context)!=expected:self.fail(name+'의 실제 인스턴스 값이 불투명 기준 '+str(expected)+'로 확정되지 않습니다.',selected,context)
            # Color, normal and roughness graphs cannot turn an opaque closure
            # transparent. They remain intact and fully observed by capture;
            # Shader-to-RGB/color groups are not mistaken for surface closures.
        finally:
            self.active.remove(key);self.done.add(key)


def opaque_material(material):
    if not material.use_nodes or material.node_tree is None:raise ValueError('배경의 비노드 재질은 아직 분리 캡처를 지원하지 않습니다: '+material.name_full)
    outputs=[n for n in material.node_tree.nodes if n.type=='OUTPUT_MATERIAL' and n.is_active_output]
    if len(outputs)!=1:raise ValueError('배경의 실제 Surface 출력이 필요합니다: '+material.name_full)
    output=outputs[0]
    if port(output,'Volume').is_linked:raise ValueError('배경 볼륨의 색별 투과 분리는 후속 구현입니다: '+material.name_full)
    _Surface(material).shader(port(output,'Surface'));return output
