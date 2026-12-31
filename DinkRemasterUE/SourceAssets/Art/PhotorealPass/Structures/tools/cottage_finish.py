"""Clean the reed, oak and lead details shared by the fieldstone cottages."""
import bmesh


def finish_lods(lods, stats, straw_slot, straw_tile, oak_tile):
    """Remove collapsed shells, unwrap cut ends and retain usable tangents."""
    for level, ob in enumerate(lods):
        mesh = ob.data
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        if level:
            # At a distance, the decimator flattens tiny lead strips and
            # pegs to coincident, opposing triangles with no solid left.
            flat = []
            seen = set()
            for vert in bm.verts:
                if vert in seen:
                    continue
                shell, stack = set(), [vert]
                while stack:
                    v = stack.pop()
                    if v in shell:
                        continue
                    shell.add(v)
                    stack.extend(e.other_vert(v) for e in v.link_edges)
                seen.update(shell)
                if len(shell) < 4:
                    flat.extend(shell)
                elif len(shell) == 4:
                    a, b, c, d = (v.co for v in shell)
                    if abs((b - a).cross(c - a).dot(d - a)) < 1e-9:
                        flat.extend(shell)
            bmesh.ops.delete(bm, geom=flat, context='VERTS')
        if any(not e.is_manifold for e in bm.edges):
            raise ValueError('Open edge on ' + ob.name)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        stats[f'lod{level}_triangles'] = len(mesh.polygons)
        uv = mesh.uv_layers.active.data
        mesh.calc_tangents()
        for face in mesh.polygons:
            loops = face.loop_indices
            a, b, c = (uv[k].uv for k in loops)
            if abs((b - a).cross(c - a)) > 1e-8 and all(mesh.loops[k].tangent.length > .5 for k in loops):
                continue
            axis = max(range(3), key=lambda i: abs(face.normal[i]))
            tile = straw_tile if face.material_index == straw_slot else oak_tile
            for k in loops:
                point = mesh.vertices[mesh.loops[k].vertex_index].co
                uv[k].uv = (point[(axis + 1) % 3] / tile, point[(axis + 2) % 3] / tile)
        mesh.free_tangents()
        mesh.update()
        # Almost collinear returns after decimation can round to a
        # zero-angle corner in MikkTSpace. Keep a millimetre of relief.
        for face in mesh.polygons:
            if face.material_index != straw_slot:
                continue
            a, b, c = (mesh.vertices[v].co for v in face.vertices)
            span = max((b - a).length, (c - a).length, (b - c).length)
            if 2 * face.area >= .001 * span:
                continue
            verts = [mesh.vertices[v] for v in face.vertices]
            def altitude(i):
                origin = verts[i - 1].co
                base = (verts[i - 2].co - origin).normalized()
                delta = verts[i].co - origin
                return delta - base * base.dot(delta)
            tip = min(range(3), key=lambda i: altitude(i).length)
            h = altitude(tip)
            verts[tip].co += h.normalized() * max(.0, .001 - h.length)
        mesh.update()
        # Smooth shading across folded returns can cancel the tangent at
        # very short ends. Split these few faces and map along their plane.
        # Splitting a short return changes its neighbour's tangent fan.
        # Re-evaluate that fan before accepting any exported corner.
        for attempt in range(4):
            mesh.calc_tangents()
            ends = [p for p in mesh.polygons if any(mesh.loops[k].tangent.length < .5 for k in p.loop_indices)]
            mesh.free_tangents()
            if not ends:
                break
            for face in ends:
                face.use_smooth = False
                a, b, c = [mesh.vertices[i].co for i in face.vertices]
                along = max((b - a, c - a, b - c), key=lambda v: v.length).normalized()
                across = face.normal.cross(along)
                for k in face.loop_indices:
                    mesh.edges[mesh.loops[k].edge_index].use_edge_sharp = True
                    v = mesh.vertices[mesh.loops[k].vertex_index].co - a
                    uv[k].uv = (along.dot(v), across.dot(v))
            mesh.update()
        else:
            raise ValueError(f'Unresolved tangents on {ob.name}')
