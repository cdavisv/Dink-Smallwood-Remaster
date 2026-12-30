"""The people ported from PhotorealPass/Unclaimed onto the mannequin rig (npc_port.py), and the colour variants the
importer makes of them and of the Mother and Milder (Characters/NPC/variants.json).
The countryman (NPC/Peasant) is no longer ported: he is a character of his own since 23 Nov 2026 (townsfolk.py);
of the old man only the clothes still come from the port. The girl is no longer ported either: since 30 Nov 2026 she is
the maiden made a child (girl_build.py, run_girl.sh)."""
NPCS = {
    'Knight': dict(src='npc_knight_blue/Knight', asset='SK_Knight_PR', set='NpcM', families=['npc_knight_blue'], pole_xy=(.298, -.0726), body=dict(uv=(0.1367, 0.9668), half=0.0195, inside=.90),
                   weak=['Plate harness, each plate a solid of its own baked apart from the others (30 Dec 2026), rigid on one bone except the shoulders, fingers half closed; the body under it is tubes and a lofted trunk in the harness\'s mail (npc_port.py add_body), enough to close the joints, not an anatomy.',
                         'The pole axe stands upright beside him on the root bone; the idle clip Guard_Stand closes his right fist on it, a walking knight lets go of it.']),
    # townsfolk since 23 Nov 2026 (townsfolk.py body='port'): only their clothes come from this port
    'Merchant': dict(src='npc_merchant_blue/Merchant', asset='SK_Merchant_PR', set='NpcM', families=['npc_merchant_blue'], townsfolk=True),
    # townsfolk: since 23 Nov 2026 only his habit, shoes and cane come from this port (townsfolk.py body='port'); npc_port.py never exports him
    'OldMan': dict(src='npc_old_man/Old_Man', asset='SK_Old_Man_PR', set='NpcM', families=['npc_old_man'], townsfolk=True,
                   weak=['The staff stands upright beside him on the root bone: his hand does not hold it.']),
    # since 28 Dec 2026 only his doublet, hose and boots come from this port (townsfolk.py body='port'); king_seated.py seats him and exports the set piece
    'King': dict(src='king_on_throne/King', asset='SK_King_PR', set='NpcM', families=['king_on_throne'], townsfolk=True),
    'Gnome': dict(src='npc_gnome_purple/Gnome_Wizard', asset='SK_Gnome_Wizard_PR', set='NpcM', families=['npc_gnome_purple'], townsfolk=True,
                  weak=['A small man carried onto the adult rig and scaled down by the placement.']),
}
