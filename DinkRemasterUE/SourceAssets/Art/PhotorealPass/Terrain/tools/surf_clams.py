"""Bedded surf clams for beach frames 92/2 and 92/3. Units are metres."""
import math

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np


# Keep the original patch span and base pivot, including at distance.
SPAN = {
    'A': (.34645241, .28675365, .03072792),
    'B': (.33164617, .33726630, .03391534),
    'C': (.24722761, .27554926, .03178641),
}


def outline(count, phase):
    """Use the same fan as scatter_build.valve, returning across the hinge."""
    a = np.linspace(-1, 1, count-3) * math.radians(104)
    radius = np.cos(.60*a)**1.25 * (1+.035*np.sin(2*a+.6))
    x, y = radius*np.sin(a), -radius*np.cos(a)*.94
    # Keep the two leaves apart along the straight edge of the hinge.
    y = np.minimum(y, .02)
    xy = np.column_stack((np.r_[x, .16, 0, -.16], np.r_[y, .018, .01, .018]))
    wear = .009*np.sin(11*np.arctan2(xy[:,0],.02-xy[:,1])+phase) + .006*np.cos(phase)
    return xy, wear


class Patch:
    def __init__(self):
        self.vertices, self.faces, self.uvs, self.flat = [], [], [], []

    def valve(self, xy, yaw, size, tilt, sink, phase, opened, wing, far):
        # The profile runs from the visible centre over the lip to a flat
        # foot. Never slice a hole through a valve to bury it in the sand.
        if opened:
            count = 16 if far else 24
            top = .077
            profile = ((.59,.116), (.96,.270), (1.,.257), (.49,0.)) if far else (
                (.45,.090), (.76,.165), (.959,.276), (1.,.265), (.81,.121), (.49,0.))
            edge = 2 if far else 3
        else:
            count = 18 if far else 24
            top = .348
            profile = ((.42,.328), (.83,.212), (1.,.139), (.961,.119), (.67,0.)) if far else (
                (.31,.338), (.60,.287), (.83,.212), (1.,.139), (.961,.119), (.982,.101), (.67,0.))
            edge = 3 if far else 4
        rim, wear = outline(count, phase)
        center = np.array([.015*math.cos(phase), -.427 if opened else -.34])
        base = len(self.vertices)
        rot = math.radians(yaw)
        transform = np.array([[math.cos(rot), -math.sin(rot)], [math.sin(rot), math.cos(rot)]])
        coords = []

        def point(p, z):
            coords.append(p)
            x, y = p
            if opened:
                y -= .035
                if wing:
                    y = -y
                    x += .017
            else:
                y += .44
            world = xy + transform @ np.array([x,y])*size
            self.vertices.append((*world, size*z))

        point(center, top)
        bands = []
        for j, (radius,height) in enumerate(profile):
            # Reserve the full fan for the rolled rim. The smaller inner
            # and underside rings only need every other meridian.
            step = 2 if opened and not far and j not in (2,3) else 1
            bands.append(list(range(len(coords), len(coords)+count//step)))
            for i in range(0,count,step):
                end = rim[i]
                p = center + (end-center)*radius
                # Growth asymmetry and wear are strongest on the outer margin.
                lean = math.sin(math.radians(tilt))*(p[1]-center[1])*.56
                z = height*(1.1-sink*.5) + lean + wear[i]*radius**2
                point(p, z if height else 0.)
        point(center, 0.)

        def face(ids, inside, flat=False):
            if wing:
                ids = ids[::-1]
            # The right two atlas columns carry the complete valves. The
            # left pair was baked after the singles were cut at ground level.
            cell = 2 + wing if inside else 3
            uv = []
            for index in ids:
                x,y = coords[index]
                if not inside:
                    # Slightly different growth bands on neighbouring valves.
                    x *= .96
                    y *= .926+.043*math.cos(phase)
                u = (cell+.03-.94*y/1.02)*.25
                v = (.015 if inside else .515)+.47*(x/2.05+.5)
                uv.append((u,v))
            self.faces.append(tuple(base+i for i in ids))
            self.uvs.extend(uv)
            self.flat.append(flat)

        for i,a in enumerate(bands[0]):
            face((0,a,bands[0][(i+1)%len(bands[0])]), opened)
        for ring, (inner,outer) in enumerate(zip(bands,bands[1:]),1):
            # Use a triangle fan at a change in sampling density.
            size = min(len(inner),len(outer))
            for i in range(size):
                j = (i+1)%size
                pearl = opened and ring<=edge
                if len(inner)<len(outer):
                    a,b,c = outer[2*i],outer[2*i+1],outer[2*j]
                    face((inner[i],a,b),pearl)
                    face((inner[i],b,inner[j]),pearl)
                    face((inner[j],b,c),pearl)
                elif len(outer)<len(inner):
                    a,b,c = inner[2*i],inner[2*i+1],inner[2*j]
                    face((a,outer[i],b),pearl)
                    face((b,outer[i],outer[j]),pearl)
                    face((b,outer[j],c),pearl)
                else:
                    face((inner[i],outer[i],outer[j],inner[j]),pearl)
        for i,a in enumerate(bands[-1]):
            face((len(coords)-1,bands[-1][(i+1)%len(bands[-1])],a),False,True)

    def object(self, name, level):
        # The runtime uses the bounds to seat the instance on the landscape.
        verts = np.array(self.vertices)
        size = np.array(SPAN[name[-1]])
        verts = (verts - verts.min(axis=0))*size/np.ptp(verts,axis=0)
        verts[:,:2] -= .5*size[:2]
        label = f'{name}_LOD{level}'
        mesh = bpy.data.meshes.new(label)
        mesh.from_pydata(verts.tolist(), [], self.faces)
        mesh.materials.append(bpy.data.materials['MI_Scatter_Clam'])
        mesh.uv_layers.new(name='UVMap').data.foreach_set('uv', np.float32(self.uvs).ravel())
        mesh.polygons.foreach_set('use_smooth', [not f for f in self.flat])
        mesh.update()
        if mesh.validate():
            raise ValueError(f'{label}: invalid topology')
        # A tight layout can put the lip of one valve through another
        # even when both outlines look sound from overhead.
        mesh.calc_loop_triangles()
        triangles = [tuple(t.vertices) for t in mesh.loop_triangles]
        tree = BVHTree.FromPolygons([v.co for v in mesh.vertices], triangles, all_triangles=True)
        for a,b in tree.overlap(tree):
            if a<b and not set(triangles[a]).intersection(triangles[b]):
                raise ValueError(f'{label}: overlapping faces {a} and {b}')
        return bpy.data.objects.new(label,mesh)


def build(name, parts, level):
    patch = Patch()
    for i, (source, x, y, yaw, scale, tilt, sink) in enumerate(parts):
        opened = source.endswith('_Open')
        for wing in range(2 if opened else 1):
            patch.valve(np.array([x,y]), yaw, .058*scale*(1-.015*wing), tilt, sink,
                        i*2.39+wing*.74+yaw*.01, opened, wing, level==1)
    return patch.object(name, level)
