"""Refresh the grain asset and seating without moving the reviewed screen 407 gate."""

import copy


def refit_feed(installed, generated):
    result = copy.deepcopy(installed)
    name = '/Game/Dink/Kits/PigPen/SM_FeedScatter_Wheat_01.SM_FeedScatter_Wheat_01'
    expected = {'S407_P37_Feed', 'S407_P59_Feed'}

    def rows(doc):
        feeds = [r for r in doc['elements'] if r['mesh'] == name]
        if (
            doc['screen'] != 407
            or len(feeds) != 2
            or {r['name'] for r in feeds} != expected
            or any(r['collision'] for r in feeds)
        ):
            raise ValueError('Expected both non-colliding feed placements in the pig pen')
        return {r['name']: r for r in feeds}

    def grain(doc):
        (asset,) = (a for a in doc['assets'] if a['mesh'] == name)
        if asset['expected_lods'] != 3:
            raise ValueError('The grain needs three authored LODs')
        return asset

    source = rows(generated)
    for key, spill in rows(result).items():
        spill['world_cm'][2] = source[key]['world_cm'][2]
    grain(result)['expected_size_cm'] = list(grain(generated)['expected_size_cm'])
    return result
