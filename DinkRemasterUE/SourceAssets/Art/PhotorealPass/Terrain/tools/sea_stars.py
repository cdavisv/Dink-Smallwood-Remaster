"""Five swept arms, a continuous central disc and separate dorsal and oral UV islands."""
import math

import bmesh
import bpy
from mathutils.bvhtree import BVHTree
import numpy as np


# Length, lateral sweep, reverse curve and lifted tip in millimetres.
POSES = {
    'A': [(78, 8, -3, 1), (67, -13, 4, 6), (75, 4, 5, 0), (71, -6, -4, 1), (64, 14, 4, 4)],
    'B': [(68, -12, 2, 7), (78, 6, 4, 1), (69, 13, -2, 3), (75, -11, 3, 0), (77, 2, -5, 2)],
}
# Preserve the delivered near mesh envelope including its base-centred pivot.
SIZE = {'A': (.13683, .10034, .017), 'B': (.13707, .13544, .017)}
RESOLUTION = {'sculpt': (148, 80, 48, 44), 'near': (7, 10, 6, 2), 'far': (4, 8, 4, 2)}


def relief(arm, a, b, x, y, t, q, dorsal, phase):
    """Uneven carinal spines, smaller flanking ossicles and paired tube feet."""
    drift = .58*np.sin(a*.37+arm) + .36*np.sin(a*.76+phase)
    d = b + drift
    ridge = np.exp(-(d/1.66)**2) * np.maximum(0, np.cos(1.23*a + .74*np.sin(.34*a+arm)+phase))**1.25
    row = np.rint(d/4.15)
    off = np.sin(row*3.1+arm+.28*a)
    spots = np.maximum(0, np.cos(a*1.39 + 2.8*row + .95*off))**1.4
    sides = spots*np.exp(-((d-4.15*row+.38*off)/1.14)**2)*(row!=0)
    fine = np.maximum(0, np.cos(1.87*a+.5*drift))**2 * np.exp(-((np.abs(q)-.8)/.095)**2)
    knobs = (ridge+.67*sides+.42*fine)*(.83+.17*np.sin(.54*a+1.1*b+phase))
    # Blend to scattered rosettes at the disc, without a radial seam.
    centre = np.maximum(0, np.cos(x*1.44+.7*np.sin(y)) * np.sin(y*1.26+.6*np.cos(.55*x)))**2
    blend = np.clip((a-11)/12, 0, 1)
    knobs = (.59*centre*(1-blend)+knobs*blend)*(1-(q*q)**4)
    plate = np.exp(-(((x-6)**2+(y-5)**2)/6.5)**2)
    knobs *= 1-plate
    feet = np.exp(-((np.abs(q)-.27)/.14)**2) * np.maximum(0,np.cos(a*2.5+.6*drift))**2
    feet *= np.clip((a-7)/9,0,1)
    fade = np.clip((1-t)*10,0,1)
    z = np.where(dorsal, .86*knobs+.78*plate, -.46*feet)*fade
    mark = np.where(dorsal, np.where(plate>.30, .5+.5*plate, .5*knobs), .5*feet)
    return z, np.clip(mark*fade,0,1)


def star(letter, detail, name):
    steps, above, below, disc = RESOLUTION[detail]
    around = above + below
    phase = .28 if letter=='A' else -.31
    vertices, coords, attributes, faces, dorsal = [], [], [], [], []
    rings = {True: [], False: []}
    width = 15.5
    shoulder = width/math.tan(math.pi/5)

    def face(ids, top):
        faces.append(ids if top else ids[::-1])
        dorsal.append(top)

    def sample(arm, u, q, top, radius=1.):
        length, sweep, bend, lift = POSES[letter][arm]
        angle = arm*math.tau/5 + phase
        c, s = math.cos(angle), math.sin(angle)
        a = (shoulder+(length-shoulder)*u)*radius
        # Round the notches between arms and leave a full, blunt tip.
        cuff = 1-.125*(1-np.exp(-24*u))+.072*np.sin(np.pi*u)
        taper = np.maximum(0,1-u)**.36*(1-.22*u)*cuff
        b = width*q*radius*taper
        # Keep the texture chart straight while the centre line curves.
        xx, yy = c*a-s*b, s*a+c*b
        offset = sweep*u**1.85+bend*np.sin(u*math.pi)**2
        x, y = xx-s*offset, yy+c*offset
        side = np.sqrt(np.maximum(0,1-q*q))
        curl = lift*np.clip((u-.6)/.4,0,1)**2 + .55*np.sin(math.pi*u)**2*(1+math.sin(arm))
        rim = 4.4 - 2*u
        # Use a single radial dome across the five sectors. Each arm begins
        # with exactly the same section as the disc at the joining chord.
        r2 = (shoulder**2+(q*width)**2)/(shoulder**2+width**2)
        dome = np.sqrt(np.maximum(0,1-(r2*radius**2)**2))
        arch = np.sqrt(np.maximum(0,1-r2*r2))
        groove = 1.18*np.exp(-(q/.24)**2)
        upper = 12.1*arch*np.sqrt(1-u)*(1-.17*u)
        lower = (-4.1*side + groove)*np.sqrt(1-u)
        z = rim+curl+np.where(top,upper,lower)
        if radius < 1:
            z = rim + np.where(top,12.1*dome,-3.35+(lower+3.35)*radius**3)
        # A soft web of tissue joins adjacent arms. Lift the valley lip
        # without raising the foot pads or the five outer tips.
        web = np.exp(-((a-shoulder)/9)**2) * ((q*radius)**2)**2
        z += web*np.where(top, 2.8, 2.8*(1-side)**2)
        if detail=='sculpt':
            dz, mark = relief(arm,a,b,xx,yy,u,q,top,phase)
            if not np.isfinite(dz).all() or not np.isfinite(mark).all():
                raise ValueError('Non-finite sculpt detail')
            z += dz
            attributes.extend(np.column_stack((a/length,abs(q)*radius,~top,mark)))
        vertices.extend(np.column_stack((x,y,z)))
        coords.extend(np.column_stack((xx,yy)))

    # Each shoulder ends at the next arm's start. Share the endpoints between
    # neighbours and between the two faces of the disc.
    roots = []
    for arm in range(5):
        start = len(vertices)
        # Spend more samples on the visible, steeper dorsal arc.
        theta = np.r_[np.arange(above)*math.pi/above, math.pi+np.arange(below)*math.pi/below]
        fraction = np.arange(steps)/steps
        ts = .5-.5*np.cos(math.pi*fraction)
        u, th = np.repeat(ts,around), np.tile(theta,steps)
        sample(arm,u,-np.cos(th),th<=math.pi)
        ids = np.arange(start,start+steps*around).reshape(steps,around)
        roots.append(ids)
        tip = len(vertices)
        sample(arm,np.ones(1),np.zeros(1),np.ones(1,dtype=bool))
        for j in range(around):
            k = (j+1)%around
            for row, nxt in zip(ids,ids[1:]):
                quad = (row[j],nxt[j],nxt[k],row[k])
                # The lower half of the ring already runs in reverse.
                faces.append(quad)
                dorsal.append(j<above)
            faces.append((ids[-1,j],tip,ids[-1,k]))
            dorsal.append(j<above)

    for arm, ids in enumerate(roots):
        for top in (True,False):
            half = above if top else below
            outer = ids[0,np.arange(half)*(1 if top else -1)]
            rings[top].extend(outer)
    for top, outer in rings.items():
        half = above if top else below
        for i in range(disc,0,-1):
            inner = []
            for arm in range(5):
                inner.extend(range(len(vertices),len(vertices)+half))
                q = -np.cos(np.arange(half)*math.pi/half)
                sample(arm,np.zeros(half),q,np.full(half,top),i/(disc+1))
            for j in range(len(inner)):
                k = (j+1)%len(inner)
                face((inner[j],outer[j],outer[k],inner[k]),top)
            outer = inner
        centre = len(vertices)
        sample(0,np.zeros(1),np.zeros(1),np.full(1,top),0)
        for j in range(len(outer)):
            face((centre,outer[j],outer[(j+1)%len(outer)]),top)

    v = np.asarray(vertices)
    v = (v-v.min(axis=0))/np.ptp(v,axis=0)
    size = SIZE[letter]
    v = (v-[.5,.5,0])*size
    if not np.isfinite(v).all():
        raise ValueError('Non-finite vertex coordinates')
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(v.tolist(),[],faces)
    mesh.update()
    if detail=='sculpt':
        attr = mesh.color_attributes.new('st','FLOAT_COLOR','POINT')
        attr.data.foreach_set('color',np.asarray(attributes,dtype=np.float32).ravel())
    else:
        layer = mesh.uv_layers.new(name='UVMap')
        chart = np.asarray(coords)/168 + .5
        for poly, top in zip(mesh.polygons,dorsal):
            for loop in poly.loop_indices:
                x,y = chart[mesh.loops[loop].vertex_index]
                layer.data[loop].uv = (x,(y+int(top))*.5)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    # Weld only the five paired valley points. Some samples near a lifted
    # tip are closer together than the old global merge threshold.
    bm.verts.ensure_lookup_table()
    seams = [bm.verts[int(ids[0,j])] for ids in roots for j in (0,above)]
    bmesh.ops.remove_doubles(bm,verts=seams,dist=.000001)
    if not all(e.is_contiguous for e in bm.edges):
        raise ValueError(f'{name} open or twisted seam')
    if detail!='sculpt':
        # Relax the five valleys. Each extreme lies on an arm tip or the disc
        # centre, so fairing the inside of the shoulder preserves the bounds.
        inner = [v for v in bm.verts if (v.co.x/size[0])**2 + (v.co.y/size[1])**2 < .072
                 and 0.00001 < v.co.z < size[2]-.00001]
        for _ in range(3):
            bmesh.ops.smooth_vert(bm, verts=inner, factor=.32,
                                  use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bmesh.ops.triangulate(bm,faces=list(bm.faces),quad_method='BEAUTY')
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    mesh.polygons.foreach_set('use_smooth',[True]*len(mesh.polygons))
    if detail!='sculpt':
        # The underside is shallow. Keep its normals from pulling the
        # visible shoulder down into the contact shadow at the UV cut.
        up = [p for p in mesh.polygons if p.normal.z>0]
        rim = {i for p in up for i in p.vertices}
        normals = []
        for v in mesh.vertices:
            n = v.normal.copy()
            if v.index in rim and n.z < .12:
                n.z = .12
            normals.append(n.normalized())
        # At the outermost tips the oral face can be nearly horizontal.
        # Keep a shared normal in the forward hemisphere of every incident face.
        for face in mesh.polygons:
            for i in face.vertices:
                dot = normals[i].dot(face.normal)
                if dot < .04:
                    normals[i] = (normals[i]+(.04-dot)*face.normal).normalized()
        if any(normals[i].dot(f.normal)<=0 for f in mesh.polygons for i in f.vertices):
            raise ValueError(f'{name} invalid corner normal')
        mesh.normals_split_custom_set_from_vertices(normals)
        triangles = [tuple(p.vertices) for p in mesh.polygons]
        tree = BVHTree.FromPolygons([v.co for v in mesh.vertices],triangles,all_triangles=True)
        for i,j in tree.overlap(tree):
            if i<j and set(triangles[i]).isdisjoint(triangles[j]):
                raise ValueError(f'{name} overlapping faces {i} and {j}')
    obj = bpy.data.objects.new(name,mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj['uv_ready'] = 1
    return obj
