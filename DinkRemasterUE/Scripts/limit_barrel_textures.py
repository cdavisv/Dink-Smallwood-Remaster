"""Verify the installed barrel maps. DINK_BARREL_LIMIT=apply sets the cap and colour filter."""
import hashlib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import barrel_contract as C


def main():
    import unreal as U

    mode = os.environ.get('DINK_BARREL_LIMIT', 'verify')
    C.require(mode in ('apply', 'verify'), 'Unknown barrel texture operation')
    flags = U.SystemLibrary.get_command_line().lower().split()
    C.require('-run=pythonscript' in flags, 'Commandlet only')
    if mode == 'verify':
        C.require('-allowcommandletrendering' in flags and '-nullrhi' not in flags,
                  'Verify built sizes with -AllowCommandletRendering and a graphics device')
    root = Path(U.Paths.convert_relative_path_to_full(U.Paths.project_dir())).resolve()
    source = root / 'SourceAssets/Art/Stonebrook/Refinements/PhotorealBarrelV1'
    plan = C.load_plan(source, check_pixels=False)
    asset, = plan['assets']
    limit = C.texture_limit(root, asset)
    out = root / 'Saved/Art/BarrelTextureLimit' / mode
    out.mkdir(parents=True, exist_ok=True)
    compression = {'BC': U.TextureCompressionSettings.TC_DEFAULT,
                   'N': U.TextureCompressionSettings.TC_NORMALMAP,
                   'ORM': U.TextureCompressionSettings.TC_MASKS}
    pending = []
    results = {}
    # Inspect every map, including its original 2048 px payload, before saving any package.
    for role in C.ROLES:
        name = asset['textures'][role]
        path = root / C.package_file(name)
        C.require(path.is_file() and path.resolve() == path, 'Missing barrel map ' + name)
        tex = U.EditorAssetLibrary.load_asset(name)
        C.require(isinstance(tex, U.Texture2D) and tex.get_path_name() == C.object_path(name), 'Unexpected asset ' + name)
        relative = asset['texture_files'][role]
        imported = tex.get_editor_property('asset_import_data')
        C.validate_native_source_filename(source, relative, imported.extract_filenames(), plan['source_sha256'][relative])
        for key, value in [('srgb', role == 'BC'), ('flip_green_channel', role == 'N'),
                           ('compression_settings', compression[role])]:
            C.require(tex.get_editor_property(key) == value, name + ' ' + key)
        target = out / (tex.get_name() + '.png')
        task = U.AssetExportTask()
        task.object, task.filename, task.exporter = tex, str(target), U.TextureExporterPNG()
        task.automated = True
        task.prompt, task.replace_identical = False, True
        C.require(U.Exporter.run_asset_export_task(task), 'Texture.Source export failed')
        pixels = C.png_rgb(target)
        C.require(pixels[:2] == (2048, 2048) and pixels == C.png_rgb(source / relative), 'Source pixels changed on ' + name)
        current = tex.get_editor_property('max_texture_size')
        if mode == 'verify':
            # During compilation the size getter returns the 32 px placeholder.
            world = U.get_editor_subsystem(U.UnrealEditorSubsystem).get_editor_world()
            U.SystemLibrary.execute_console_command(world, 'Editor.AsyncTextureCompilationFinishAll')
        size = (tex.blueprint_get_size_x(), tex.blueprint_get_size_y())
        results[role] = dict(source_rgb_sha256=hashlib.sha256(pixels[2]).hexdigest(),
                             source_size=pixels[:2], loaded_size=size, loaded_limit=current, target=limit)
        settings = C.texture_settings(U, role, limit)
        changes = {key: value for key, value in settings.items() if tex.get_editor_property(key) != value}
        results[role]['settings'] = {key: str(tex.get_editor_property(key)) for key in settings}
        if mode == 'verify':
            C.require(not changes, f'{name}: unexpected settings {list(changes)}')
            C.require(current == limit and size == (limit, limit), f'{name}: saved limit {current}, built size {size}')
        elif changes:
            C.require(current in (0, limit, 2048), f'{name}: unexpected existing limit {current}')
            pending.append((tex, path, C.sha(path), changes))
    for tex, path, prior, changes in pending:
        C.require(C.sha(path) == prior, 'Package changed during readback')
        for key, value in changes.items():
            tex.set_editor_property(key, value)
        C.require(U.EditorAssetLibrary.save_loaded_asset(tex, only_if_is_dirty=False), 'Texture save failed')
    (out / 'report.json').write_text(json.dumps(dict(mode=mode, maps=results, saved=len(pending)), indent=2) + '\n')
    print('BARREL TEXTURES OK', mode, 'saved', len(pending))


if __name__ == '__main__':
    main()
