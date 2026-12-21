"""Connected cloth components and four-influence skinning shared by the character fits."""

def pieces(mesh):
    parents = list(range(len(mesh.vertices)))

    def find(i):
        while i != parents[i]:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    for edge in mesh.edges:
        i, j = map(find, edge.vertices)
        parents[i] = j
    groups = {}
    for v in mesh.vertices:
        groups.setdefault(find(v.index), []).append(v)
    for f in mesh.polygons:
        group = groups.pop(find(f.vertices[0]), None)
        if group:
            yield mesh.materials[f.material_index].name.split('_PR_')[-1].split('.')[0], group


def smooth(lo, hi, value):
    t = max(0., min(1., (value-lo)/(hi-lo)))
    return t*t*(3-2*t)


def bind(obj, vertex, weights, blend=1.):
    groups = obj.vertex_groups
    old = {groups[g.group].name:g.weight for g in vertex.groups}
    keys = old.keys() | weights.keys()
    out = {k:old.get(k, 0.)*(1-blend) + weights.get(k, 0.)*blend for k in keys}
    active = sorted(((-w, name) for name, w in out.items() if w > .0001))[:4]
    total = sum(-v for v, name in active)
    for name in old:
        groups[name].remove([vertex.index])
    for value, name in active:
        groups[name].add([vertex.index], -value/total, 'REPLACE')
