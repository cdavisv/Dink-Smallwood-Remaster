"""blender -b <SM_..._PR.blend> --python corpse_parts.py -- <out.npz>: triangles, UVs, positions and loose parts of a corpse for corpse_paint.py"""
import bpy,sys,numpy as np
a=sys.argv[sys.argv.index('--')+1:]; o=next(o for o in bpy.data.objects if o.name.startswith(('SM_Corpse','SM_Dink'))); me=o.data; me.calc_loop_triangles()
T=[t for t in me.loop_triangles if t.material_index==0]
V=np.array([v.co[:] for v in me.vertices],np.float32); uv=np.zeros(len(me.loops)*2,np.float32); me.uv_layers.active.data.foreach_get('uv',uv); uv=uv.reshape(-1,2)
L=np.array([t.loops[:] for t in T]); I=np.array([t.vertices[:] for t in T])
# loose parts
p=np.arange(len(V))
def f(i):
    while p[i]!=i: p[i]=p[p[i]]; i=p[i]
    return i
for e in me.edges:
    a1,b1=f(e.vertices[0]),f(e.vertices[1])
    if a1!=b1: p[a1]=b1
part=np.array([f(i) for i in range(len(V))]); np.savez(a[0],V=V,I=I,uv=uv[L],part=part,N=np.array([v.normal[:] for v in me.vertices],np.float32))
from collections import Counter
c=Counter(part[I[:,0]])
for k,n in c.most_common(25): q=V[part==k]; print('PART',k,n,q.min(0).round(2),q.max(0).round(2))
print('PARTS',len(c),'map',[ (n.image.name,n.image.size[:]) for n in me.materials[0].node_tree.nodes if n.type=='TEX_IMAGE'])
