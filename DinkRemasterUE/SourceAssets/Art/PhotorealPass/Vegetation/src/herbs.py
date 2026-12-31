"""Plantain, broad-leaved dock and nettles for sequence 65 and ground scatter."""
from math import cos, sin, pi, tau

import numpy as np
from bl_tree import MeshB, nrm

# Original near envelopes. The anchor is at the centre of the base.
PLANTAIN = 'SM_Veg_Weed_Small_01'
DOCK = 'SM_Veg_Weed_Small_02'
NETTLE = 'SM_Veg_Weed_Sprig_01'
SIZE = {
    PLANTAIN: (.37280590, .44993948, .29114178),
    DOCK: (.53311456, .51713664, .25538900),
    NETTLE: (.29615072, .25761256, .42640197),
}
UP = np.array([0.,0.,1.])


def radial(a):
    return np.array([cos(a), sin(a), 0.])


def stem(mb, axis, sections, rect, phase, sides):
    """Tapered stalk with shared ring vertices and a separate UV seam."""
    side = nrm(np.cross(axis,np.eye(3)[np.argmin(abs(axis))]))
    along = np.cross(axis,side)
    u0,v0,u1,v1 = rect
    start = mb.nv()
    for j,(p,r,wind) in enumerate(sections):
        for i in range(sides):
            a = tau*i/sides
            normal = side*cos(a)+along*sin(a)
            mb.v.append(p+r*normal)
            mb.n.append(normal)
            mb.col.append((0,phase,wind,0))
            if j==0:
                continue
            n = start+j*sides
            a,b = n+i,n+(i+1)%sides
            u,w = u0+(u1-u0)*i/sides,u0+(u1-u0)*(i+1)/sides
            low = v0+(v1-v0)*(.22+.56*(j-1)/(len(sections)-1))
            high = v0+(v1-v0)*(.22+.56*j/(len(sections)-1))
            mb.faces.append((a-sides,b-sides,b,a))
            mb.uv.append(((u,low),(w,low),(w,high),(u,high)))
            mb.mat.append(0)
    for base,sign in [(start,-1),(mb.nv()-sides,1)]:
        for j in range(1,sides-1):
            indices = (0,j,j+1)[::sign]
            mb.faces.append(tuple(base+k for k in indices))
            mb.uv.append([((u0+u1)/2+.42*(u1-u0)*cos(tau*k/sides),
                           (v0+v1)/2+.05*sin(tau*k/sides)) for k in indices])
            mb.mat.append(0)


def leaf(mb, kind, lod, rect, root, heading, elevation, curl, length, width, roll, phase, wind, grid=None):
    """Sweep a curved, creased blade around its vein, from stalk to tip."""
    # Start inside the opaque leaf base, where the petiole ends. The centre
    # vein drifts left on the atlas, particularly on the plantain tile.
    if kind==PLANTAIN:
        vstart,centres = .318,(.61,.574,.524,.49,.477)
    elif kind==DOCK:
        vstart,centres = .122,(.46,.501,.508,.484,.455)
    else:
        vstart,centres = .022,(.5,)*5
    if grid is not None:
        rows,cols = grid
    elif kind==NETTLE:
        rows,cols = ((5,2),(3,2),(2,1))[lod]
    else:
        rows,cols = ((10,4),(6,2),(4 if kind==DOCK else 3,2))[lod]
    out,side = radial(heading),radial(heading+pi/2)
    u0,v0,u1,v1 = rect
    verts,normals,coords,colors,faces = [],[],[],[],[]
    reverse = sin(phase*31)<0
    for j in range(rows+1):
        t = j/rows
        # Integrate an arc analytically so tips stay fixed across LODs.
        el = elevation-curl*t
        d = out*cos(el)+UP*sin(el)
        arch = (out*(sin(elevation)-sin(el))+UP*(cos(el)-cos(elevation)))/curl
        mid = root+length*arch+side*(length*.087*sin(phase*23)*t*t)
        twist = roll*t+.16*sin(phase*tau+4*t)
        across = side*cos(twist)+np.cross(d,side)*sin(twist)
        normal = nrm(np.cross(d,across))
        center = np.interp(t,np.linspace(0,1,5),centres)
        if reverse:
            center = 1-center
        # Use less transparent space near the tip and stem. Keep both
        # sides of the widest part, including the holes in the dock tile.
        spread = (.34+.66*min(1,5*t))*(.34+.66*min(1,(1-t)*5))
        if kind==NETTLE:
            spread = 1-.7*t**3
        for i in range(cols+1):
            x = 2*i/cols-1
            u = center+x*(1-center if x>0 else center)*spread
            offset = (u-center)*width
            edge = abs(x)*spread
            wave = (.071 if kind==DOCK else .039)*sin(t*18+phase*12+2*x)
            cup = .142*edge-.112*edge**2+.049*edge*(1-t)
            height = width*(cup+wave*edge**1.6)*min(1,t*6)
            verts.append(mid+across*offset+normal*height)
            slope = (.27-.43*edge+wave*3)*np.sign(x)
            normals.append(nrm(normal-across*slope+.24*UP))
            coords.append((u0+(u1-u0)*(1-u if reverse else u),v0+(v1-v0)*(vstart+(.988-vstart)*t)))
            colors.append((0,phase,wind+(.83-wind)*t**1.6*(.8+.2*edge),0))
            if j and i:
                k = j*(cols+1)+i
                faces.append((k-cols-2,k-1,k,k-cols-1))
    mb.poly(verts,normals,coords,0,colors,faces)


def rosette(mb, kind, lod, plant, dock, strips):
    # Azimuth, initial elevation, droop, length, width and roll. The young
    # leaves are shorter, more upright and more tightly rolled.
    if kind==DOCK:
        blades = [(4,48,79,31,13,22),(147,57,74,29,12,-27),(264,48,71,27,12,34),
                  (83,52,67,25,11,-17),(206,42,61,24,10,24),(315,69,58,22,9,-34),
                  (107,81,45,19,7,28),(178,83,29,15,5,-45)]
    else:
        blades = [(10,36,58,22,8,15),(153,39,58,21,8,-27),(278,40,68,24,8,24),
                  (81,35,53,20,7,-25),(222,41,64,21,8,31),(327,47,79,19,7,-28),
                  (119,59,67,18,7,19),(183,51,51,16,6,-36),(45,67,54,15,6,38),
                  (256,71,51,14,5,-21),(306,74,38,12,4,35)]
    for i,(yaw,angle,fall,size,width,roll) in enumerate(blades):
        a,el,curl,twist = np.deg2rad([yaw,angle,fall,roll])
        phase = (.13+.382*i)%1
        length = size*.01
        out = radial(a)
        axis = out*cos(el)+UP*sin(el)
        base = out*.004+UP*.001
        neck = base+axis*length*(.17 if kind==DOCK else .22)
        radius = .003 if kind==DOCK else .0021
        stem(mb,axis,[(base,radius,0),(neck,.77*radius,.07)],strips[1],phase,(5,4,3)[lod])
        # Older plantain leaves have a darker, more weathered surface. Use the
        # broad tile at plantain proportions for the outer whorl.
        tile = DOCK if kind==DOCK or i in (0,1,2,4,5) else PLANTAIN
        leaf(mb,tile,lod,dock if tile==DOCK else plant,neck-axis*.001,a,el,curl,
             length*.85,width*.01,twist,phase,.07)


def spikes(mb, lod, strips):
    for a,h,phase in [(1.18,.244,.28),(3.54,.194,.81)]:
        axis = nrm(UP+.28*radial(a))
        origin = radial(a)*.005
        sections = []
        for t in ((0,.25,.5,.75,1),(0,.5,1),(0,1))[lod]:
            p = origin+axis*h*t+radial(a+1.5)*(.017*sin(t*pi))
            sections.append((p,.0025-.0009*t,.35*t*t))
        stem(mb,axis,sections,strips[1],phase,(5,4,3)[lod])
        tip = sections[-1][0]
        rings = (12,6,3)[lod]
        profile = []
        for j in range(rings+1):
            t = j/rings
            r = .0021+.0039*sin(pi*t)**.55+.0008*(j%2)
            profile.append((tip+axis*(.051*t-.002),r,.35+.11*t))
        stem(mb,axis,profile,strips[3],phase,(7,5,3)[lod])


def nettles(mb, lod, rect, strips):
    for s,(a,height,pairs) in enumerate(((.4,.421,6),(2.6,.338,5),(4.53,.253,4))):
        phase = .17+s*.29
        out = radial(a)
        axis = nrm(UP+.176*out)
        origin = out*(.015+.008*s)
        sections = []
        for j in range(pairs+2):
            t = 0 if j==0 else (1 if j>pairs else (j-.29)/pairs)
            p = origin+axis*t*height+radial(a+1.4)*(.013*sin(t*pi*1.4))
            weight = .33*t*t
            sections.append((p,.0033-.002*t,weight))
            if j==pairs+1:
                # Paired young leaves close the top of the stem.
                for side in (0,1):
                    leaf(mb,NETTLE,lod,rect,p,a+side*pi,1.32,.59,.029,.012,
                         .29*(-1)**side,phase,weight)
                continue
            if j==0:
                continue
            length = (.094+.014*sin(4*t)-.041*t)*(1-.075*s)
            for side in (0,1):
                yaw = a+.53+j*1.757+side*pi+.11*sin(j+s)
                el = .43+.55*t**3+.16*sin(j*2.3+side*4)
                leaf(mb,NETTLE,lod,rect,p,yaw,el,.68+.29*cos(j+side),length,
                     length*(.52+.085*sin(j*2)),.37*cos(yaw*3),phase,weight)
        stem(mb,axis,sections,strips[1],phase,(5,4,3)[lod])


def build(name,lod,material,plant,dock,nettle,strips):
    mb = MeshB()
    if name==NETTLE:
        nettles(mb,lod,nettle,strips)
    else:
        rosette(mb,name,lod,plant,dock,strips)
        if name==PLANTAIN:
            spikes(mb,lod,strips)
    v = np.asarray(mb.v)
    v[:,2] = np.maximum(0,v[:,2])
    size = np.array(SIZE[name])
    scale = size/np.ptp(v,axis=0)
    mb.v = list((v-v.min(0))*scale-size*[.5,.5,0])
    mb.n = [nrm(n/scale) for n in mb.n]
    return mb.build(f'{name}_LOD{lod}',[material],orient=False)
