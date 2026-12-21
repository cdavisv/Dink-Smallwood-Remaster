"""Fit the low, open granite patches to their ground without changing any walk mask."""
from pathlib import Path
import json
import math

import numpy as np
from PIL import Image

# Each run shares a terrain grid. Coordinates start at its western edge.
# Each dome is (centre in map pixels, two radii, summit metres, angle).
# Summit heights are absolute so a scoped update can be repeated in place.
DOMES = {
    (58,): [(472, 192, 83, 43, 1.01, 8), (431, 228, 62, 32, .77, -15)],
    (59,): [(164, 278, 27, 19, .40, 28)],
    (92,): [(69, 263, 34, 21, .50, 31), (88, 288, 24, 16, .37, 14)],
    (122,): [(392, 104, 55, 31, .73, -19), (430, 129, 62, 26, .82, 9),
             (498, 118, 46, 39, .94, 31)],
    (124,): [(401, 320, 53, 19, .58, 15), (454, 310, 46, 37, .93, -24),
             (516, 322, 46, 31, .73, 28)],
    (160,): [(222, 169, 32, 27, .53, 22)],
    (276, 277): [(496, 314, 48, 18, .55, 2), (560, 325, 56, 23, .73, 12),
                 (607, 309, 64, 39, 1.12, -15), (658, 323, 35, 28, .73, 29)],
    (348, 349): [(515, 146, 63, 33, 1.46, -12), (577, 141, 54, 29, 1.33, -21),
                 (626, 161, 56, 35, 1.13, -26), (669, 147, 32, 19, .84, 9)],
    (377,): [(341, 293, 53, 32, .53, -12), (389, 310, 43, 38, .62, -25),
             (465, 297, 66, 46, .77, -15), (512, 291, 42, 26, .39, 5)],
    # The unblocked town patch beside the wall on 505 stays level.
    (505,): [],
    (523,): [(161, 244, 62, 31, 1.46, -17), (232, 271, 72, 36, 1.73, 15),
             (279, 240, 39, 43, 1.76, -15)],
    (573,): [],
    (735,): [(194, 325, 49, 23, .78, 11), (255, 313, 54, 21, 1.16, -8)],
    (765, 766): [(573, 333, 55, 36, .85, 22), (615, 298, 54, 43, 1.01, -41),
                 (1042, 126, 56, 28, .94, 9)],
}
SCREENS = tuple(n for row in DOMES for n in row)


def sample_mask(bundle, s, x, y):
    """Sample the actual shared shore and material weights, including the residual fourth layer."""
    with Image.open(bundle/s['ground_mask']) as im:
        data = np.asarray(im, float)/255.
    layer = [v['name'] for v in s['ground_layers']].index('GraniteScree')
    gravel = data[:, :, layer] if layer < 3 else np.clip(1.-data[:, :, :3].sum(2), 0., 1.)

    def sample(a):
        u, v = np.clip(x/600., 0., 1.)*(a.shape[1]-1), np.clip(y/400., 0., 1.)*(a.shape[0]-1)
        i, j = np.minimum(u.astype(int), a.shape[1]-2), np.minimum(v.astype(int), a.shape[0]-2)
        fx, fy = u-i, v-j
        return ((1-fx)*a[j,i]+fx*a[j,i+1])*(1-fy) + ((1-fx)*a[j+1,i]+fx*a[j+1,i+1])*fy
    return sample(gravel), sample(data[:, :, 3])


def protected(group, placements, warps):
    for p in placements:
        if p['screen'] in group:
            pad = 48 if p['class_id']=='dink_dead' else 38 if p['is_warp'] or p['script'] else 24
            yield p['map_x']+600*group.index(p['screen']), p['map_y'], pad
    for w in warps:
        if w['dst_valid'] and w['dst_screen'] in group:
            yield w['dst_x']+600*group.index(w['dst_screen']), w['dst_y'], 38


def rock_beds(grids, bundle, screens, placements):
    """Raise only painted, dry granite. Preserve high relief, cliff traces, actors and landings."""
    warps = json.loads((bundle/'warps.json').read_text())['warps']
    for group, peaks in DOMES.items():
        if not peaks or not all(n in grids for n in group):
            continue
        z = np.column_stack([grids[group[0]], *[grids[n][:, 1:] for n in group[1:]]])
        y, x = np.indices(z.shape)*10
        apron = np.zeros_like(z)
        for u, v, a, b, h, angle in peaks:
            c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            d = (((x-u)*c+(y-v)*s)/a)**2 + (((y-v)*c-(x-u)*s)/b)**2
            apron = np.maximum(apron, h*np.maximum(1.-d, 0.)**1.15)
        for j, n in enumerate(group):
            band = np.s_[:, j*60:j*60+61]
            stone, dry = sample_mask(bundle, screens[n], x[band]-j*600, y[band])
            apron[band] *= np.clip((stone-.18)*3.5, 0., 1.)*(dry>.96)
        for i, j, radius in protected(group, placements, warps):
            apron[(x-i)**2+(y-j)**2 <= radius**2] = 0.
        apron[[0,-1],:] = apron[:,[0,-1]] = 0.
        # Bound new inclines on axial and diagonal steps. Never lower an
        # existing summit or deepen a channel. Work in whole millimetres.
        base = np.rint(z*1000)
        fit = np.maximum(base, np.rint(apron*1000))
        fit[apron<=0] = base[apron<=0]
        while True:
            pad = np.pad(fit, 1, mode='edge')
            axial = np.minimum.reduce([pad[1:-1,:-2], pad[1:-1,2:], pad[:-2,1:-1], pad[2:,1:-1]])
            diagonal = np.minimum.reduce([pad[:-2,:-2], pad[:-2,2:], pad[2:,:-2], pad[2:,2:]])
            new = np.maximum(base, np.minimum(fit, np.minimum(axial+177, diagonal+250)))
            if np.array_equal(new, fit):
                break
            fit = new
        for j, n in enumerate(group):
            grids[n] = fit[:, j*60:j*60+61]/1000.


def outlines(bundle, group, screens, placements, warps):
    """Probability of exposed granite, and a conservative clearance from the walkable surface."""
    from export_landforms import distance, reached_mask
    from export_import_bundle import label_components, read_index_png
    from remaster_paths import default_data_repo

    root = default_data_repo(Path(__file__).resolve().parents[1])/'tools'
    comps = json.loads((root/'analyse/out/connectivity.json').read_text())['components']
    collision = json.loads((bundle/'collision.json').read_text())['screens']
    y, x = np.indices((400,600))
    patches, walls, safe = [], [], []
    for n in group:
        s = screens[n]
        sid = s['id']
        gravel, land = sample_mask(bundle, s, x, y)
        with Image.open(bundle/s['ground_image']) as image:
            rgb = np.asarray(image.convert('RGB'), float)
        # Use the darker stone silhouettes in the original tiles. The common
        # granite layer supplies the boundary, including across a map seam.
        grain = np.clip((92.-rgb.mean(2))/65., 0., 1.)
        tone = np.asarray(Image.fromarray(grain.astype(np.float32)).resize((60,40),Image.Resampling.BOX)
                          .resize((600,400),Image.Resampling.BILINEAR))
        w = np.clip((gravel-.30)/.55, 0., 1.)*(.16+.84*tone)*(land>.96)
        if n in (276,277):
            w[y<220] = 0  # the separate high sandstone escarpment
        if n == 505:
            w[(y<126) | (x>457)] = 0  # beyond the end wall and the eaves
        patches.append(w)
        hard = np.zeros_like(x, bool)
        for key in ('solid', 'low'):
            for a,b,c,d in collision[sid][key]:
                hard[b:d,a:c] = True
        walls.append(hard)
        source = json.loads((root/f'dinkex/out/screens/{sid}.json').read_text())
        codes = read_index_png(root/'dinkex/out'/source['hardness']['image'])
        reached, _ = reached_mask(sid, codes, comps.get(sid, []))
        safe.append(reached | (codes==200))

    field = np.hstack(patches)
    wall = np.hstack(walls)
    zone = np.hstack(safe)
    labels, _ = label_components(~wall)
    rim = np.unique(np.r_[0, labels[0], labels[-1], labels[:,0], labels[:,-1]])
    # Even isolated pockets and the inside of a closed shape can host a
    # script or a warp. No tall stone where an actor can be placed.
    zone |= np.isin(labels, rim)
    for i, j, radius in protected(group, placements, warps):
        u, v = np.ogrid[:400,:field.shape[1]]
        gap = (u-j)**2 + (v-i)**2
        zone[gap <= radius**2] = True
        field[gap <= (radius-8)**2] = 0.
    clearance = distance(zone, 40)
    return field, clearance


def plates(field, clearance, seed):
    """Place irregular lenticular stones in a common strike, then pack the fines between them."""
    rng = np.random.default_rng(8041+seed)
    y, x = np.indices(field.shape)
    mask = field > .105
    # Keep a handle on the rendering budget on very broad formations.
    spacing = np.clip(np.sqrt(mask.sum()/180.), 4., 15.)
    angle = rng.uniform(-.44,.44)
    along = (x*np.cos(angle) + y*np.sin(angle))
    across = (y*np.cos(angle) - x*np.sin(angle))
    lanes = np.sin(across*.241 + np.sin(along*.046)*1.4 + seed)
    score = field*(1.+.30*lanes)*rng.uniform(.48,1.,field.shape)
    # Work large to small on a staggered set of candidates. Reserve the
    # perimeter of each chip for the darker seam and its root.
    placed = np.zeros_like(mask)
    stones = []
    for rank,(step,radius,cutoff) in enumerate(((8,1.12,.30),(4,.62,.13),(3,.33,.075))):
        yy,xx = np.nonzero(mask[::step,::step])
        xx,yy=xx*step,yy*step
        weights=score[yy,xx]
        for idx in np.argsort(-weights, kind='stable'):
            if weights[idx]<cutoff or len(stones)>=132:
                break
            a, b = int(xx[idx]), int(yy[idx])
            if placed[b,a]:
                continue
            span = (spacing+1.9)*radius*rng.uniform(.73,1.45)
            ratio = rng.uniform(.39,.83)
            theta = angle+rng.normal(0.,(.19,.39,.81)[rank])
            c,s=math.cos(theta),math.sin(theta)
            size = int(math.ceil(span))+2
            window = np.s_[max(0,b-size):b+size+1, max(0,a-size):a+size+1]
            dx,dy=x[window]-a,y[window]-b
            ellipse = np.hypot(dx*c+dy*s, (dy*c-dx*s)/ratio)/span
            kernel = ellipse < 1.
            if (placed[window][kernel].mean()>.075 or mask[window][kernel].mean()<.81
                    or kernel.sum()<.80*math.pi*span*span*ratio):
                continue
            placed[window][ellipse < 1.035] = True
            headroom = max(0.,float(clearance[b,a])*.91-span-3.)
            rise = min(.049, .0049*span)*rng.uniform(.74,1.)
            rise += min(headroom*.021, span*.026, .41)*rng.uniform(.62,1.)
            stones.append([a,b,round(span,3),round(span*ratio,3),round(theta,4),
                           round(rise,4),int(rng.integers(1000000))])
    return stones


def survey(bundle, environment):
    """Inputs for the Blender kit. World projection and elevations come from the installed atlas."""
    from export_landforms import installed_grids
    bundle = Path(bundle)
    grids = installed_grids(Path(environment))
    screens = {s['screen']:s for s in json.loads((bundle/'screens.json').read_text())['screens']}
    placements = json.loads((bundle/'placements.json').read_text())['placements']
    warps = json.loads((bundle/'warps.json').read_text())['warps']
    result = {}
    for group in DOMES:
        field, clearance = outlines(bundle, group, screens, placements, warps)
        for j, n in enumerate(group):
            band = np.s_[:, j*600:j*600+600]
            stones = plates(field[band], clearance[band], n)
            if not stones:
                raise ValueError(f'No exposed rock on {n}')
            result[n] = dict(corners=screens[n]['corners'], bed_mm=np.rint(grids[n]*1000).astype(int).tolist(),
                             stones=stones)
    return result


if __name__ == '__main__':
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    root = Path(__file__).resolve().parents[1]
    target = root/'Saved/RockBeds/fit.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    data = survey(root/'ImportData', root/'Content/Dink/Data/Environment')
    target.write_text(json.dumps(data, separators=(',',':'))+'\n')
    for n, row in data.items():
        print(n, len(row['stones']), 'stones, maximum rise', max(t[5] for t in row['stones']))
