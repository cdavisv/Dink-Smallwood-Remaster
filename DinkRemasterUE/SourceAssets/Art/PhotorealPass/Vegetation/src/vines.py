"""Forked dungeon climbers and the exposed runners on the Stonebrook ridge."""
import math
import random

import numpy as np
from bl_tree import BANDS, MeshB, nrm, recenter, game_mat

NAMES = tuple(f'SM_Veg_HangingVines_{i:02}' for i in range(1,7))
UP = np.array([0.,0.,1.])


def smooth(knots,steps):
    """Catmull-Rom interpolation. Keep every junction at all distances."""
    curve = []
    for i in range(len(knots)-1):
        a,b,c,d = (knots[max(0,min(j,len(knots)-1))] for j in range(i-1,i+3))
        for step in range(steps):
            t = step/steps
            curve.append(b+.5*t*(c-a+t*(2*a-5*b+4*c-d+t*(3*b-a-3*c+d))))
    return np.array(curve+[knots[-1]])


class Growth:
    def __init__(self,kind,lod):
        self.kind = kind
        self.lod = lod
        self.rng = random.Random(8210+kind)
        self.mesh = MeshB()
        self.shoots = []

    def cane(self,points,radius,end=.004,leaves=()):
        """Measurements in centimetres. Endpoints are embedded or capped."""
        knots = np.array(points,dtype=float)*.01
        lod = self.lod
        woody = radius>1.6
        path = smooth(knots,(3,2,1)[lod])
        width = np.linspace(radius*.01,end,len(path))
        sides = ((7,5,4) if woody else (6,4,3))[lod]
        phase = self.rng.random()
        start = self.mesh.nv()
        self.mesh.tube(path,width,sides,'limb',1,.49,wind=(0,phase,0,0),
                       radial=lambda i,a:1+.082*math.cos(3*a+.09*i+phase),cap=True)
        # Close the cut end even on buried branches. The end grain uses
        # a small disk within the same bark band as the sides.
        m = self.mesh
        center = m.nv()
        m.v.append(path[0])
        m.n.append(nrm(path[0]-path[1]))
        m.col.append((0,phase,0,0))
        vc = sum(BANDS['limb'])/2
        ring = [(.5+.09*math.cos(i*math.tau/sides),vc+.09*math.sin(i*math.tau/sides))
                for i in range(sides)]
        for j in range(sides):
            k = (j+1)%sides
            m.faces.append((start+k,start+j,center))
            m.uv.append((ring[k],ring[j],(.5,vc)))
            m.mat.append(0)
        for index,side in leaves:
            self.shoots.append((knots[index],side))
        return points

    def pendant(self):
        rng = self.rng
        weave = random.Random(self.kind+55)
        mirror = -1 if self.kind in (2,3) else 1
        # Paired leaders divide at a knot in the stone. The backing tenon
        # disappears into the wall. Keep all free tails in front of it.
        knot = (0,6,214)
        self.cane([(-6,-19,222),(-2,-3,221),knot,(11,9,222),(26,4,228),(34,-12,228)],4.1,.016)
        for sign in (-1,1):
            s = sign*mirror
            dx = rng.uniform(.74,1.18)
            t = rng.uniform(0.,12.) if sign==1 else rng.uniform(27.,55.)
            bend = weave.uniform(-.24,.19)
            def p(x,y,z):
                drift = bend*(214-z)+7*math.sin((214-z)*.035+self.kind)
                return (s*x*dx+drift+rng.uniform(-2,2),y+rng.uniform(-2,2),z+t*(1-z/215))
            branch = self.cane([knot,p(16,12,206),p(19,10,188),p(29,13,176),p(36,10,151),
                                p(23,9,130),p(17,15,108),p(22,19,83),p(31,16,69),
                                p(30,14,45),p(40,18,27),p(38,20,4)],3.35,.008,
                               [(2,s),(4,-s),(7,-s),(8,s),(10,-s)])
            if sign==1:
                self.cane([branch[1],p(32,8,202),p(47,11,206),p(60,14,192),p(60,15,177),
                           p(50,16,163),p(52,18,151)],1.72,.004,[(2,-s),(3,s),(4,-s),(5,s)])
                self.cane([branch[5],p(36,14,119),p(47,9,111),p(48,16,92),
                           p(43,19,85)],1.5,.003,[(1,s),(2,-s),(3,s)])
                self.cane([branch[8],p(16,20,61),p(6,17,47),p(9,14,33),p(18,17,26),
                           p(24,18,36)],1.08,.0025,[(1,-s),(3,s)])
                self.cane([branch[3],p(13,16,169),p(8,18,154),p(14,13,146)],1.22,.003,[(1,-s),(2,s)])
            else:
                self.cane([branch[2],p(40,8,190),p(52,12,182),p(49,18,168),
                           p(37,12,161),branch[4]],1.42,.007,[(1,-s),(2,s),(3,-s)])
                self.cane([branch[5],p(41,14,128),p(57,9,116),p(62,12,95),p(56,19,74),
                           p(51,23,63),p(52,18,46),p(60,16,41)],1.5,.003,[(1,s),(3,s),(5,-s),(6,s)])
                self.cane([branch[7],p(5,13,87),p(4,8,100),p(11,12,109)],
                          1.2,.0025,[(1,-s),(2,s)])
                # A finer stem winds round one leader and threads through
                # the fork. Each crossing keeps its depth when simplified.
                helix = [branch[1]]
                for j in range(1,8):
                    center = np.asarray(branch[j])
                    for t in (.33,.67,1.):
                        a = 2.68*(j+t)
                        pt = center*(1-t)+np.asarray(branch[j+1])*t
                        helix.append(pt+[4.1*math.sin(a),4.1*math.cos(a),0])
                self.cane(helix,.91,.003,[(5,s),(11,-s),(17,s)])
        self.cane([knot,(5,14,201),(-3,16,188),(-5,12,175),(3,16,165),
                   (8,19,148),(3,17,134),(-6,14,132)],1.44,.003,[(2,1),(3,-1),(5,1),(6,-1)])
        self.cane([knot,(-8,11,217),(-22,10,227),(-37,1,223),(-45,-9,214)],2.2,.011,
                  [(1,1),(2,-1),(3,1)])

    def runner(self):
        # The open ridge has no lintel. The old root rises through the soil
        # and splits into short climbing canes and curled lateral runners.
        alt = self.kind==6
        root = (0,0,29)
        self.cane([(1,-4,-14),(-5,-1,4),root,(-4,8,41),(-21,11,49),(-31,6,62)],6.7,.016,
                  [(3,1),(4,-1)])
        rng = self.rng
        for i in range(4):
            a = 2.4*i + (.62 if alt else 0)
            def p(u,v,z):
                return (math.cos(a)*u-math.sin(a)*v,math.sin(a)*u+math.cos(a)*v,z)
            h = (36 if i<2 else 12)+rng.uniform(-7,11)
            arm = self.cane([root,p(13,-4,35),p(23,1,28+h*.48),p(35,5,23+h),
                             p(45,-6,29+h),p(49,-5,41+h),p(59,4,47+h),
                             p(69,9,47+h),p(73,11,40+h)],2.85,.005,[(2,-1),(4,1),(6,1),(7,-1)])
            self.cane([arm[3],p(44,19,22+h),p(55,25,19+h),p(67,27,8+h),
                       p(70,20,5+h),p(67,16,9+h)],1.66,.003,[(1,1),(2,-1),(3,1)])
            self.cane([arm[2],p(17,-12,39+h*.4),p(15,-21,50+h*.6),
                       p(20,-28,51+h*.7)],1.32,.003,[(1,-1),(2,1)])
            self.cane([root,p(11,4,20),p(22,6,11),p(31,0,-9)],3.75,.013)

    def leaf(self,base,side,scale=1.):
        rng = self.rng
        phase = rng.random()
        angle = rng.uniform(-.4,.9) if self.kind<5 else rng.uniform(-math.pi,math.pi)
        blade = nrm(np.array([side*math.cos(angle),math.sin(angle),rng.uniform(-1.6,.42)]))
        across = nrm(np.cross(blade,UP))
        across = nrm(across+rng.uniform(-1.8,1.8)*np.cross(across,blade))
        length = rng.uniform(.118,.214)*scale
        width = length*rng.uniform(.46,.68)
        # Use the two intact broad leaves of the shared ground-cover atlas.
        u = rng.choice((.625,.875))
        rows,cols = ((4,2),(2,1),(1,1))[self.lod]
        verts,normals,uv,colors,faces = [],[],[],[],[]
        for i in range(rows+1):
            t = i/rows
            mid = base+length*(blade*t+UP*(.32*t*(1-t)))
            for j in range(cols+1):
                x = j/cols-.5
                normal = nrm(np.cross(across,blade)+.42*UP)
                verts.append(mid+width*(across*x+normal*.22*abs(x)*math.sin(math.pi*t)))
                normals.append(nrm(normal-across*x*.55))
                uv.append((u+x*.246,.503+.494*t))
                colors.append((0.,phase,.55*t*t,0.))
                if i and j:
                    b = len(verts)-1
                    faces.append((b-cols-2,b-cols-1,b,b-1))
        self.mesh.poly(verts,normals,uv,1,colors,faces)

    def build(self,name):
        if self.kind<5:
            self.pendant()
        else:
            self.runner()
        for i,(base,side) in enumerate(self.shoots):
            self.leaf(base,side)
            if i%3==0 or base[2]>1.82:
                self.leaf(base,-side,.74)
                if i%2:
                    self.leaf(base,side,.58)
        # Convert local outward depth to the wall normal in the level.
        # Blender's FBX import into Unreal reflects Y.
        right,front = {1:((1,0,0),(0,-1,0)),2:((-1,0,0),(0,1,0)),
                       3:((0,1,0),(1,0,0)),4:((0,-1,0),(-1,0,0))}.get(
                           self.kind,((1,0,0),(0,-1,0)))
        rot = np.array([right,front,UP])
        self.mesh.v = list(np.asarray(self.mesh.v)@rot)
        self.mesh.n = list(np.asarray(self.mesh.n)@rot)
        recenter(self.mesh)
        return self.mesh.build(f'{name}_LOD{self.lod}',[
            game_mat('MI_Veg_DarkBark','T_Veg_DarkBark'),
            game_mat('MI_Veg_GroundCover','T_Veg_GroundCover',alpha=True,translucency=.3)])


def build(name,lod):
    return Growth(NAMES.index(name)+1,lod).build(name)
