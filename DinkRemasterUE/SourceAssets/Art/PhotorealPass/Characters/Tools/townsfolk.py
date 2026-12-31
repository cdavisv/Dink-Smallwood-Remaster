"""The townsfolk that are characters of their own in the character pipeline (second pass, queue rows SP-04 / SP-09).

The first pass ported the people of PhotorealPass/Unclaimed onto the mannequin rig by their skin weights (npc_port.py):
plain base faces, modelled cap hair, mitten hands. A figure listed here no longer comes from that port. It is built the
way Seth is (seth_build.py): the hero's body, hands and clothes with a head stage, a skin set and a strand groom of its
own, the clothes turned to the colours of its 1997 pictures (townsfolk_outfit.py), the hero's pack and straps left
off, and the things the pictures give it (a hat, a staff) made and painted by townsfolk_pack.py.

    run_townsfolk.sh <Name>         every stage in order (the list is in that file)

A figure in a robe keeps the clothes of its Unclaimed source (`body='port'`, townsfolk_port_pack.py): only the head, the
hands, the hair and the beard are new. `src`: its folder and texture stem under Unclaimed/. `drop` / `gear`: boxes
(x0, x1, y0, y1, z0, z1, metres on the mannequin rig); a piece of the ported outfit that lies inside a drop box goes (a
modelled beard), one inside a gear box moves to the Gear slot (shoes, a cane). `undersleeve`: a narrow tube of the robe's
cloth from the hand up the forearm (townsfolk_port_pack.py), so no hand hangs in a wide sleeve.

`robe`: the clothes of the source are replaced by simulated cloth (robe_sim.py and its three partners). `grip`: that hand is closed round a
stick for good (hand_grip.py, cane_path.py). `gear_set='hero'`: the Gear slot shows the hero's gear maps (his boots).

`junk`: parts of Dink/Work/dink_packed.blend the figure does not wear (the bracers stay on every figure: the hero's
sleeves end above the wrist and his skin has no forearm under them). `outfit` may give a part the gain None: it then takes the
brightness of the jerkin, so shirt sleeves and jerkin read as ONE sleeved coat; `mottle` wears the cloth unevenly. `gear_red`: colour and gain for the hero's red
bracer leather. `outfit`: (jerkin, shirt, trousers) target colours
and gains for the hero's outfit map. `props`: what townsfolk_pack.py adds, each in a rectangle of the gear atlas that the
junked parts leave free (checked against the UVs of the parts that stay)."""
NO_PACK = ['Pack', 'PackFlap', 'PackStrap_l', 'PackStrap_r', 'PackBuckle_l', 'PackBuckle_r', 'ShoulderStrap_l', 'ShoulderStrap_r']
TOWNSFOLK = {
    # people/peasant2, pictures 411-419: a countryman in a brown belted coat over olive trousers and dark boots, a wide
    # flat straw hat with a dark knob, a pale cloth round his neck, a long pole in his right hand
    'Peasant': dict(
        families=['npc_peasant'], animation_set='NpcM', placement_scale=0.95, iris='96,74,48', eye_seed=11,
        junk=NO_PACK + ['BracerLace_l', 'BracerLace_r'], gear_red=((0.34, 0.185, 0.10), 2.9),
        # one coat: the hero's jerkin and the sleeves of his shirt in the same weathered brown (the sleeves take the jerkin's brightness), the leather cuffs with them
        outfit=dict(jerkin=((0.40, 0.215, 0.115), 3.1), shirt=((0.40, 0.215, 0.115), None), trousers=((0.17, 0.18, 0.085), 3.0), mottle=0.30),
        props=dict(hat=dict(rect=(0.070, 0.143, 0.395, 0.622), radius=0.255, crown_r=0.098, crown_h=0.062, drop=0.050, sink=0.052, tilt=-7.0, seed=411),
                   staff=dict(rect=(0.472, 0.640, 0.793, 0.881), xy=(-0.30, -0.10), grip_z=1.17, length=2.02, radius=0.0155, seed=413),      # xy and grip_z = POLE of AnimationPassV1 clips_people.py (Guard_Stand closes the right fist there)
                   # the pale cloth of the pictures: wound once round the neck over the coat's collar, knotted in front, two ends on the chest
                   scarf=dict(rect=(0.480, 0.705, 0.770, 0.985), ring=(0.076, 0.072), tube=0.028, z=(1.487, 1.523, 1.517), tails=(0.135, 0.105), col=(0.60, 0.585, 0.545), seed=415)),
        what='the countryman of pictures 411-419 (people/peasant2): straw hat, neck cloth and pole',
        weak=['The body, the hands and the cut of the clothes are the hero\'s: his jerkin and the sleeves of his shirt in one brown read as a sleeved coat with turned leather cuffs, but the armhole of the jerkin is still there as a shoulder seam and the coat ends at the belt line of the hero\'s jerkin.',
              'The neck cloth has modelled folds and a painted weave. Its ends follow the upper body without independent swing.',
              'The pole stands upright on the root bone where the idle clip Guard_Stand closes his right fist (bind_people_classes.py GUARDS): a walking man lets go of it and it glides beside him.',
              'The hat and the pole are painted by townsfolk_pack.py (plaited straw, peeled wood), not baked from modelled straw.',
              'The face is sculpted with the kit\'s face operations (cfg/head.json): a weathered man of no particular likeness.']),
    # people/oldman, pictures 231-239 (Ethel of SCR_002 is drawn with it): a stooped figure in a brown hooded habit, long grey hair
    # and beard, a cane
    'OldMan': dict(
        body='port', robe=True, grip='r', gear_set='hero', skirt={}, src=('npc_old_man/Old_Man', 'Old_Man_PR'), families=['npc_old_man'], animation_set='NpcM', placement_scale=0.87, iris='118,126,132', eye_seed=23,
        drop=[(-0.11, 0.11, -0.21, 0.0, 1.38, 1.63)], gear=[(-0.25, 0.25, -0.25, 0.10, -0.01, 0.20), (-0.40, -0.28, -0.12, -0.02, -0.01, 1.35)],
        undersleeve=dict(over=0.012, length=0.085, r0=0.033, r1=0.039),      # a forearm's worth of under-sleeve inside each wide sleeve (the hero's skin ends at the wrist)
        what='the old man of pictures 231-239 (people/oldman): brown habit, grey hair and beard, a cane',
        weak=['The habit, its cape and the rope are simulated and modelled cloth (robe_sim.py) that follows the bones: the hem and the rope ends do not swing on their own.',
              'The boots are the hero\'s, cut lower.',
              'His right hand is closed round the cane for good (hand_grip.py): his right arm keeps the hold of the stoop while he walks (`hold` in creatures.json), so the cane stays upright but its foot is not planted step by step.',
              'He is modelled upright and stoops over his cane by the clip AN_Stoop_Stand; the skirt is fitted to the steps of the common walk and to that stoop, not to other clips.',
              'Hair and beard are cards rigid on the head bone: the beard does not swing and a deep nod carries it into the chest.',
              'The face is sculpted with the kit\'s face operations (cfg/head.json): an old man of no particular likeness.']),
    # people/gnome/purple, pictures 561-569 (Martridge of SCR_006): a squat little man with a head as big as a grown man's, a long
    # grey beard to the belt, a tall pointed hat with stars, a tunic with yellow sleeves, a belt, brown boots
    'Gnome': dict(cloth=dict(belt=1.12, keep=1.05, free=.86), trousers_cut=(.34, .78),      # the join of the new skirt lies under his belt
       
        body='port', skirt={}, src=('npc_gnome_purple/Gnome_Wizard', 'Gnome_Wizard_PR'), families=['npc_gnome_purple'], animation_set='NpcM', placement_scale=0.536, iris='92,112,128', eye_seed=561,
        drop=[(-0.14, 0.14, -0.28, -0.01, 1.28, 1.64)], gear=[(-0.26, 0.26, -0.27, 0.14, -0.02, 0.47)],
        # The port scales him 1.8 times onto the rig and the placement brings him back: a head of the hero's size would be half a
        # man's. townsfolk_grow.py grows head, hair and beard about the base of the neck (as seth_build.py does for Seth) and
        # sets the hat of the source on the grown head: `hat` = lowest z of the hat in the port, its scale, and where the
        # centre of its brim goes (x, y, z on the rig); hair inside the hat is cut away.
        head_scale=1.65, hat=dict(z0=1.68, scale=1.32, to=(0.0, -0.046, 1.833), tilt=-6.0),      # 1.5 / 1.2 until 30 Nov 2026: in the game he still read as a small man (the head carries the figure in the pictures)
        # The 1997 gnome is squat: a barrel of a body, thick short limbs, big hands. On the man's skeleton the height is given;
        # townsfolk_grow.py makes him stout instead (`girth`): trunk bones (sideways, front to back), limbs about their axis,
        # hands as a whole, feet in length and width.
        # Second measure (30 Nov 2026, after the first was seen in the game: stout in Blender's rest pose, nearly a man's build at the play
        # camera with the arms down): half as wide again at the belly, limbs to match, and the skirt down to the boots so that the
        # man's long legs do not show (the short legs of the pictures cannot be had on this skeleton).
        girth=dict(trunk={'pelvis': (1.46, 1.56), 'spine_01': (1.54, 1.70), 'spine_02': (1.54, 1.72), 'spine_03': (1.48, 1.62), 'spine_04': (1.36, 1.42), 'spine_05': (1.18, 1.18),
                          'clavicle_l': (1.16, 1.12), 'clavicle_r': (1.16, 1.12)},
                   limbs={'thigh': 1.52, 'calf': 1.46, 'upperarm': 1.46, 'lowerarm': 1.44}, hands=1.60, feet=1.30, hem=dict(z0=0.98, z1=0.45, drop=0.20)),
        what='the gnome of pictures 561-569 (people/gnome/purple): pointed hat with stars, grey beard to the belt, yellow sleeves',
        weak=['The tunic, the belt, the boots and the hat are those of the Unclaimed source, carried onto the rig by its own skin weights: swept shapes with a painted weave, no cloth simulation.',
              'He is as tall on the rig as a man and brought down by the placement; the squat build of 1997 is girth on the man\'s skeleton (townsfolk_grow.py `girth`): a stout trunk, thick limbs and large hands, but legs of a man\'s proportion, not the short legs of the pictures.',
              'Hair and beard are cards rigid on the head bone: the beard does not swing and a deep nod carries it into the belly.',
              'The hat is rigid on the head bone; its point does not sway.',
              'The face is sculpted with the kit\'s face operations (cfg/head.json): an old gnome of no particular likeness.']),
    # people/merchant, pictures 341-349 (red), 371-379 (blue), 381-389 (green), 391-399 (purple): a townsman in a knee-length belted
    # coat with a fur mantle on the shoulders, dark trousers and tall boots. The blue one is this figure; green, red and purple are
    # colour twins (npc_variants.py).
    'Merchant': dict(
        body='port', robe=True, twins=['MerchantGreen', 'MerchantRed', 'MerchantPurple'], src=('npc_merchant_blue/Merchant', 'Merchant_PR'), families=['npc_merchant_blue'], animation_set='NpcM', placement_scale=0.932, iris='84,66,44', eye_seed=37,
        gear=[(-0.24, 0.24, -0.25, 0.13, -0.02, 0.42)],
        # The soft round cap of the blue, green and purple pictures (townsfolk_cap.py): the hull of head and hair above a rim plane
        # (z = rim[0] + rim[1] * y on the rig; the face is at y < 0), its cloth a disc of the coat's skirt in the atlas (`uv`: centre
        # u, v and radius; of a simulated coat cfg/cap_uv.json, robe_pack.py). The red twin is bare-headed: his Gear colour map hides it (npc_variants.py, the Gear slot is masked).
        cap=dict(centre=(0.0, -0.005, 1.700), rim=(1.7365, -0.196), uv=(0.36, 0.705, 0.088), margin=0.006, puff=0.006, band=0.005, top=0.008),
        what='the merchant of pictures 371-379 (people/merchant/blue): belted coat to the thigh with a slit front and vent, a heavy grey shawl, knitted trousers, tall boots',
        weak=['Coat and shawl are draped cloth (robe_sim.py) carried by bone weights: they follow the legs and arms, they do not swing on their own.',
              'The trousers and boots are the hero\'s, slimmed under the coat, filled out at the heel and baked and painted anew (robe_build.py, robe_paint.py).',
              'The cap of the blue, green and purple figures (townsfolk_cap.py) is a smooth soft shape drawn over the hull of head and hair, rigid on the head bone, its cloth a round piece of the coat\'s, gathered into the band. The red twin hides it by the alpha of his Gear map.',
              'The face is sculpted with the kit\'s face operations (cfg/head.json): a townsman of no particular likeness.']),
    # items/food, picture 421-31: King Daniel on his throne: a tall gold crown, a dark grizzled beard, a purple cloak closed at the throat,
    # scarlet doublet with three gold buttons, scarlet hose, green boots. He is made standing here and seated by king_seated.py.
    'King': dict(
        body='port', src=('king_on_throne/King', 'King_PR'), families=['king_on_throne'], animation_set='NpcM', placement_scale=1.0, iris='74,58,40', eye_seed=421,
        gear=[(-0.24, 0.24, -0.25, 0.13, -0.02, 0.46)], fabric='velvet',
        extra=('Cloak', 'Throne'),      # joined on by king_seated.py
        what='King Daniel of picture 421-31 (items/food): crowned and cloaked on his throne',
        weak=['King Daniel seated on his throne is one frozen piece on the root bone (throne, footstool, cloak and king): he does not move, breathe or turn his head.']),
}
