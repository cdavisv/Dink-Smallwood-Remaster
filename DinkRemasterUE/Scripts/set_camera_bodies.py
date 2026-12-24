"""Give the houses, castle walls, big boulders and cave rock walls a body the camera boom stops at (23 Dec 2026).

Their meshes were imported without simple collision, so UDinkEnvironmentSubsystem had nothing to block ECC_Camera with and the
outdoor camera ended inside them. The drawn triangles serve as the body (a box or hull would span eaves, gates and door recesses).
Movement is untouched: the placed components answer to the camera channel only. Re-runnable; run it after re-importing these kits.
Run through UnrealEditor-Cmd -run=pythonscript -script=Scripts/set_camera_bodies.py (Scripts/set_camera_bodies.sh).
"""
import json
import pathlib
import unreal

S, U, W = '/Game/Dink/Photoreal/Structures/', '/Game/Dink/Photoreal/Unclaimed/', '/Game/Dink/Photoreal/SnowLedge/'
MESHES = [S + n for n in ('SM_Castle_Wall_8m', 'SM_Castle_Tower_Round', 'SM_Castle_Gatehouse', 'SM_Cottage_Thatched_Small_PR',
                          'SM_Cottage_Thatched_Large_PR', 'SM_Cottage_Thatched_LShape_PR', 'SM_Cottage_Stonebrook_PR',
                          'SM_Island_Hut_Round_PR', 'SM_Island_Hut_TwoStorey_PR')] + [
    U + 'SM_Church_PR', U + 'SM_Log_Cabin_PR', W + 'SM_Snow_House_Lower_PR', W + 'SM_Snow_House_Timber_PR', W + 'SM_Snow_House_Roof_PR'] + [
    # big boulders (families.json "camera_body")
    U + 'SM_Boulder_Grey_Tall_PR', U + 'SM_Boulder_Large_PR', U + 'SM_Boulder_Flat_PR', U + 'SM_Boulder_Red_PR', U + 'SM_Boulder_White_Pair_PR',
    U + 'SM_Monument_Dink_PR', S + 'SM_Boulder_Field_A_PR', S + 'SM_Boulder_Field_B_PR',
    S + 'SM_MarshStone_PR', S + 'SM_OchreBank_PR', S + 'SM_OchreFault_PR'] + [
    # the rock walls inside the shale caves
    S + 'SM_Cave_Shale_' + n for n in 'ABCD']
FLAG = unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE

report = []
for path in MESHES:
    mesh = unreal.load_asset(path)
    if not mesh:
        raise RuntimeError('Missing mesh ' + path)
    body = mesh.get_editor_property('body_setup')
    if not body:
        raise RuntimeError('No body setup on ' + path)
    changed = body.get_editor_property('collision_trace_flag') != FLAG
    if changed:
        body.set_editor_property('collision_trace_flag', FLAG)
        if not unreal.EditorAssetLibrary.save_loaded_asset(mesh, only_if_is_dirty=False):
            raise RuntimeError('Could not save ' + path)
    report.append({'mesh': path, 'changed': changed})
out = pathlib.Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_saved_dir())) / 'Dec23' / 'camera_bodies.json'
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(report, indent=1))
unreal.log(f'CAMERA BODIES OK: {sum(r["changed"] for r in report)} of {len(report)} meshes changed')
