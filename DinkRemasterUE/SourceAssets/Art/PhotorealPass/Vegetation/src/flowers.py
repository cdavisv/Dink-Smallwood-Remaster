"""Sequence 66. All detail levels share a planting plan and wind anchors."""
from math import pi, tau, sin, cos
import numpy as np

from bl_tree import MeshB, nrm
from herbs import DOCK, PLANTAIN, UP, leaf, radial, stem

DAISIES = 'SM_Veg_Flowers_01'
MIXED = 'SM_Veg_Flowers_02'
BED = 'SM_Veg_FlowerBed_Row_01'
SIZE = {
    DAISIES: (.69667798, .42729142, .32039988),
    MIXED: (.49767334, .52779222, .44300988),
    BED: (4.6, 1.20075298, .28468215),
}

# Tip coordinates in centimetres, flower radius in mm, and the tilt towards
# the sun. Leave windows through each group from the usual road camera.
BLOOMS = {
    DAISIES: [(-30, 3,17,30,.51), (-20,-11,23,36,.37), (-14,11,27,32,.34),
              (-4,-16,14,29,.72), (2,4,30,37,.45), (9,16,21,32,.51),
              (14,-8,24,35,.24), (22,6,17,27,.52), (29,-6,20,32,.67)],
    MIXED: [(-20, 2,25,24,.56), (-13,-13,34,39,.58), (-9,17,39,27,.33),
            (1,1,42,41,.28), (5,-21,25,24,.47), (11,19,27,35,.50),
            (12,-8,35,26,.29), (21,1,21,33,.55)],
}


def blossom(mb, lod, centre, axis, r, phase, butter, rect):
    """A pollen dome with individually cupped rays and a shared flex weight."""
    u = nrm(np.cross(axis, [0.,1.,0.]))
    v = np.cross(axis,u)
    u0,v0,u1,v1 = rect
    wind = (0,phase,.46,0)

    def atlas(x,y):
        return ((u0+u1+x*(u1-u0))*.5, (v0+v1+y*(v1-v0))*.5)

    sides = (12,8,6)[lod]
    verts, normals, uv = [centre+axis*r*.19], [axis], [atlas(0,0)]
    faces = []
    for j in range(sides):
        a = tau*j/sides
        ray = u*cos(a)+v*sin(a)
        verts.append(centre+r*(.26*ray-.025*axis))
        normals.append(nrm(.7*axis+ray))
        uv.append(atlas(.195*cos(a),.195*sin(a)))
        faces.append((0,1+j,1+(j+1)%sides))
    mb.poly(verts,normals,uv,0,wind,faces)

    # The white tile has narrow transparent gaps. Sample the opaque part
    # of the east ray and use the mesh for the scalloped edges.
    petals = 5 if butter else 13
    for k in range(petals):
        a = tau*k/petals+phase*6+.032*sin(k*4+phase)
        out = cos(a)*u+sin(a)*v
        side = np.cross(axis,out)
        reach = .968+.052*cos(k*5+phase*12)
        width = (.57 if butter else .134)*(1+.09*sin(k*2))
        lift = (.54 if butter else .04)+.12*sin(k*2.7+phase*17)
        arch = -.12 if butter else .12
        verts, normals, uv, faces = [], [], [], []
        # Each arc starts under the centre. Bring the outer corners
        # forward on the yellow cups and let the longer white rays droop.
        rows = (((0,.33),(.49,.94),(.84,1),(1,.52)),
                ((0,.33),(.7,1),(1,.55)), ((0,.36),(1,.95)))[lod]
        cols = 2 if lod==0 else 1
        for j,(t,w) in enumerate(rows):
            for i in range(cols+1):
                x = 2*i/cols-1
                along = .11+(reach-.11)*t+.041*(1-x*x)*t
                height = lift*t+arch*4*t*(1-t)+.28*width*x*x*w
                height -= .036*(1-t)+.046*(k%2)*sin(t*pi)
                verts.append(centre+r*(along*out+width*x*w*side+height*axis))
                slope = lift+4*arch*(1-2*t)
                normals.append(nrm(axis-out*slope-side*x*.46))
                if butter:
                    uv.append(atlas(.29+.48*t, x*w*.23))
                else:
                    uv.append(atlas(.32+.36*t, -.046-.04*t+x*w*.029))
                if i and j:
                    b = len(verts)-1
                    faces.append((b-cols-2,b-1,b,b-cols-1))
        mb.poly(verts,normals,uv,0,wind,faces)


def clump(mb,name,lod,plant,dock,strips,daisy,buttercup):
    for k,(x,y,z,r,tilt) in enumerate(BLOOMS[name]):
        butter = name==MIXED and k%2==0
        phase = (.16+.382*k)%1
        a = np.arctan2(y,x)
        tip = np.array([x,y,z])*.01
        base = np.array([.0058*x,.0048*y,.0029])
        bend = radial(a+pi*.62)*(.012+.009*cos(k*4))
        axis = nrm(tip-base)
        sections = []
        for t in ((0,.25,.5,.75,1),(0,.5,1),(0,.5,1))[lod]:
            p = base+(tip-base)*t+bend*sin(pi*t)
            sections.append((p,.0031-.0014*t,.46*t*t))
        stem(mb,axis,sections,strips[k%2],phase,(5,4,3)[lod])
        normal = nrm(UP+tilt*radial(a+.39*sin(k*1.9))+.22*radial(-.84))
        blossom(mb,lod,tip,normal,r*.001,phase,butter,buttercup if butter else daisy)

        # One pair of low leaves and a narrower one at the stem bend.
        for j in range(3):
            start,_,weight = sections[len(sections)//2 if j==2 else 0]
            length = (.08 if j==2 else .128)*(1+.23*sin(k*5+j))
            leaf(mb,DOCK if j==0 else PLANTAIN,lod,dock if j==0 else plant,
                 start,a+j*2.4+.48*cos(k),.71+.27*j,.98-.21*j,length,
                 length*(.45-.086*j),.43*sin(a+k+j),phase,weight,
                 grid=((6,2),(3,2),(2,1))[lod])


def soil(mb,lod):
    # Common crest lines at +/-30 cm. The clods and broken edges are
    # sampled in metres so a distant furrow never jumps to a new position.
    nx,ny = ((48,16),(24,8),(12,8))[lod]
    verts, normals, uv, faces = [],[],[],[]
    for i in range(nx+1):
        x = 4.6*(i/nx-.5)
        for j in range(ny+1):
            y = 1.2*(j/ny-.5)
            crown = .5-.5*cos(y*tau/.6)
            end = min(1,(2.3-abs(x))/.36)
            rim = min(1,(.6-abs(y))/.16)
            px = x*(1-(.044+.009*sin(y*29))*(y/.6)**6*(x/2.3)**8)
            py = y+.014*sin(x*9+y*5)+.009*cos(x*14-y*3)
            clod = .010*sin(x*17+y*9)+.006*cos(x*28-y*14)+.007*sin(x*41+y*29)
            z = end*rim*(.06+.067*crown+clod)
            verts.append(np.array([px,py,z]))
            normals.append(np.zeros(3))
            uv.append((px*.5+2,py*.5+1))
            if i and j:
                k = len(verts)-1
                for f in [(k-ny-2,k-1,k),(k-ny-2,k,k-ny-1)]:
                    faces.append(f)
                    a,b,c = (verts[q] for q in f)
                    normal = np.cross(b-a,c-a)
                    for q in f:
                        normals[q] += normal
    mb.poly(verts,normals,uv,1,(0,0,0,0),faces)


def bed(mb,lod,plant,dock):
    # Start below the shallowest crest. Use the original two rows of
    # seedlings with uneven spacing, leaf age and alternating leaf rolls.
    rng = np.random.default_rng(99)
    for sign in (-1,1):
        for i in range(12):
            x = (i-5.5)*.36+rng.uniform(-.036,.036)
            y = sign*.3+rng.uniform(-.031,.031)
            root = np.array([x,y,.084])
            size = rng.uniform(.163,.228)
            twist = rng.uniform(0,tau)
            for j in range(6):
                old = j<3
                a = twist+j*2.4
                length = size*rng.uniform(.87,1.1)*(1-.061*j)
                leaf(mb,DOCK if old else PLANTAIN,lod,dock if old else plant,
                     root,a,.82+.106*j,.97-.115*j,length,length*(.59 if old else .48),
                     .54*sin(a*2.7),rng.random(),0,grid=((6,2),(3,2),(2,1))[lod])
    soil(mb,lod)


def build(name,lod,materials,plant,dock,strips,daisy,buttercup):
    mb = MeshB()
    if name==BED:
        bed(mb,lod,plant,dock)
    else:
        clump(mb,name,lod,plant,dock,strips,daisy,buttercup)
    vertices = np.asarray(mb.v)
    size = np.array(SIZE[name])
    scale = size/np.ptp(vertices,axis=0)
    mb.v = list((vertices-vertices.min(0))*scale-size*[.5,.5,0])
    mb.n = [nrm(n/scale) for n in mb.n]
    return mb.build(f'{name}_LOD{lod}',materials)
