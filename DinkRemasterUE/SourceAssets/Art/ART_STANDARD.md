# Art standard

Binding rules for every mesh, material and texture under `SourceAssets/Art` and `Content/Dink`. They build on the companion conventions ([`tools/blender/CONVENTIONS.md`](../../../tools/blender/CONVENTIONS.md): classes, pivots, units, naming, LODs, collision), which still apply where this page says nothing. Where the two disagree, this page wins.

`python3 -I Scripts/art_standard_check.py` checks sections 2 to 5, prints warnings (over a soft target) and exits 1 on any violation. It reads the library and the numbers from the tables on this page: change a rule here, not in the script.

## 1. Look

The owner's rule (`doc/remaster/REMASTER_PLAN.md` section 6, owner update 8 Nov 2026):

> photorealistic art authored in Blender, using the original sprites as guide and inspiration. Preserve Dink’s recognisable silhouette and colours (red-brown hair, grey-blue sleeves, brown jerkin/backpack, olive trousers and red bracers), the original buildings’ character and gameplay identities. Improve believable construction, materials, cloth, skin, wear and lighting. This owner request supersedes the earlier stylised-realism preference; use the original art as a design reference rather than copying its low-resolution rendering.

Consistency rules that make that look hold across the whole world:

- **Real size.** Meshes are modelled at real-world scale, like the player and the dressed screens, and are placed at real size (`fit: none` in `families.json`), not stretched to the greybox's layout-scaled cards.
- **One family looks like one family.** Every barrel in the game is the same barrel, every pine the same pine (with a stable per-placement yaw), until a variant is authored and bound on purpose. Variants that the plan requires are separate assets: scripted burnable trees look dry, bombable rocks look cracked.
- **One material library** (section 2): photoreal surfaces come from shared library materials, not from a private bake per prop.
- **Gameplay identity is never art's to change.** Origin IDs, scripts, hardness and collision stay; art that dresses a placement is visual only unless a reviewed art manifest replaces the screen's collision.

## 2. Shared material library

Static meshes (props, kit modules, foliage, buildings, doors, weapons) use materials from this table only. A new material is added to this table, with its texture set, before any mesh uses it; a material private to one prop (a unique bake such as `MI_Barrel_Oak_01_PhotoBaked`) is a violation. Characters and creatures are exempt: skin, eyes, hair and wardrobe sets belong to one rig.

| Material | Use | Defined in |
|---|---|---|
| `MI_Ruin_Timber` | Scorched oak and charred rafters on the 2048 px T_Ruin_Timber BC/N/ORM atlas, shared by the fallen door, collapsed beams and burnt room fragments | `StonebrookRuins/ruins_manifest.json`, `CottageDebris/art_manifest.json` |
| `MI_Ruin_Thatch` | Smoke-stained reed and charred thatch from the 2048 px T_Ruin_Thatch BC/N/ORM atlas | `StonebrookRuins/ruins_manifest.json` |
| `MI_Ruin_AshEmber` | Cold ash and charcoal for the two debris piles, 2048 px T_Ruin_AshEmber BC/N/ORM. The room soot decal also samples the base colour. The optional ember mask stays off after the fire. | `StonebrookRuins/ruins_manifest.json` |
| `MI_Ruin_ScorchGround` | Four feathered ground patches sharing T_Ruin_ScorchGround BC/N/ORM, 2048 px with masked base colour | `StonebrookRuins/ruins_manifest.json` |
| `MI_Joinery_Oak` | Cabinet oak, the screen 1 table and chairs, cut ends, forged fittings and glazed stock on one shared 2048 px T_Joinery BC/N/ORM sheet | `ShopShelves/art_manifest.json` |
| `MI_Bakery_Pastry` | Reusable 1024 px T_Bakery_Pastry BC/N/ORM trim sheet for rolled pastry, folded crust and glazed fruit preserves. Pair with the existing cobalt tableware. | `Stonebrook/Refinements/Bakery/art_manifest.json` |
| `MI_Hearth_Russet` | FiredClay2m with soot and individual brick tones in UV1. | `Stonebrook/Refinements/BrickHearth/art_manifest.json` |
| `MI_Hearth_Lime` | LimeMortar2m for recessed joints and the vaulted firebox ceiling. | `Stonebrook/Refinements/BrickHearth/art_manifest.json` |
| `MI_Hearth_Coal` | Non-emissive ash and carbonized wood using the BankedFire atlas. | `Stonebrook/Refinements/BrickHearth/art_manifest.json` |
| `MI_Embers_BankedFire` | Heat-stained firebrick, charcoal, glowing cracks and ash on the reusable 2048 px T_Embers_BankedFire trim sheet. ORM alpha controls ember intensity. | `Stonebrook/Refinements/Embers/art_manifest.json` |
| `MI_Chandler_Tallow` | Reusable 1024 px tallow trim for dipped candles, cooled runs, molten wax and burnt cotton. Pair with the shared worn iron. | `Stonebrook/Refinements/Chandler/art_manifest.json` |
| `MI_Kiln_Cream` | Cream finish for wheel-thrown ceramics on the shared 1024 px T_Kiln_Wheel BC/N/ORM sheet | `Pottery/art_manifest.json` |
| `MI_Kiln_Celadon` | Celadon finish for wheel-thrown ceramics on the shared 1024 px T_Kiln_Wheel BC/N/ORM sheet | `Pottery/art_manifest.json` |
| `MI_Kiln_Honey` | Honey finish for wheel-thrown ceramics on the shared 1024 px T_Kiln_Wheel BC/N/ORM sheet | `Pottery/art_manifest.json` |
| `MI_Kiln_Cobalt` | Cobalt finish for wheel-thrown ceramics on the shared 1024 px T_Kiln_Wheel BC/N/ORM sheet | `Pottery/art_manifest.json` |
| `MI_Kiln_Oxblood` | Oxblood finish for wheel-thrown ceramics on the shared 1024 px T_Kiln_Wheel BC/N/ORM sheet | `Pottery/art_manifest.json` |
| `MI_Kiln_Plum` | Plum finish for wheel-thrown ceramics on the shared 1024 px T_Kiln_Wheel BC/N/ORM sheet | `Pottery/art_manifest.json` |
| `MI_Kiln_Sage` | Sage finish for wheel-thrown ceramics on the shared 1024 px T_Kiln_Wheel BC/N/ORM sheet | `Pottery/art_manifest.json` |
| `MI_Kiln_Slate` | Slate finish for wheel-thrown ceramics on the shared 1024 px T_Kiln_Wheel BC/N/ORM sheet | `Pottery/art_manifest.json` |
| `MI_Kiln_Pewter` | Pewter finish for table metal on the shared 1024 px T_Kiln_Wheel BC/N/ORM sheet | `Pottery/art_manifest.json` |
| `MI_Prop_PotionGlass_Red` | Strength on shared procedural M_Potion_Flask glass, liquid and cork | `PhotorealPass/Props/Potion_Flask/README.md` |
| `MI_Prop_PotionGlass_Blue` | Defence on shared procedural M_Potion_Flask glass, liquid and cork | `PhotorealPass/Props/Potion_Flask/README.md` |
| `MI_Prop_PotionGlass_Purple` | Magic on shared procedural M_Potion_Flask glass, liquid and cork | `PhotorealPass/Props/Potion_Flask/README.md` |
| `MI_Prop_PotionGlass_Mega` | Cycling all-stat finish on shared procedural M_Potion_Flask glass, liquid and cork | `PhotorealPass/Props/Potion_Flask/README.md` |
| `MI_Gold_Coin_PR` | Struck sun face and reverse on the shared 512 px T_Gold_Coin_PR BC/N/ORM sheet | `PhotorealPass/Unclaimed/CoinHeaps.md` |
| `MI_Gold_Coins_Few_PR` | Eleven bevelled coins with milled rims on the shared 512 px T_Gold_Coin_PR BC/N/ORM sheet | `PhotorealPass/Unclaimed/CoinHeaps.md` |
| `MI_Gold_Pile_PR` | Layered stacks with shaded seams on the shared 512 px T_Gold_Coin_PR BC/N/ORM sheet | `PhotorealPass/Unclaimed/CoinHeaps.md` |
| `MI_Kiln_Brass` | Brass finish for table metal on the shared 1024 px T_Kiln_Wheel BC/N/ORM sheet | `Pottery/art_manifest.json` |
| `MI_PigPen_Wheat` | Loose wheat for static grain spills and thrown feed. One 512 px BC/N/ORM atlas with paired islands for each kernel. | `PigPen/art_manifest.json` |
| `MI_S440_HandTools` | Reusable ash grain, leather binding, forged iron, rivets and honed bevels for the felling axe, hatchet, tongs, rake, hoe, shovel and both poses of the scythe and pitchfork. 512 px BC/N/ORM trim sheet. | `Stonebrook440/art_manifest.json`, `Stonebrook440/tool_surfaces.py` and `FieldTools/art_manifest.json` |
| `MI_Stonebrook_FloorOakV1` | Worn oak for the short and staggered boards in screen 1. T_Stonebrook_FloorOakV1 BC/N/ORM, 2048 px. Map each continuous board within one strip of the atlas. | `Stonebrook/Refinements/FloorOakV1/material_manifest.json` |
| `MI_Stonebrook_Oak` | oak timber: planks, beams, furniture, staves, fence rails, bark | `Stonebrook/art_manifest.json` |
| `MI_Stonebrook_Limewash` | limewashed plaster and timber walls | `Stonebrook/art_manifest.json` |
| `MI_Stonebrook_Fieldstone` | fieldstone masonry, hearths, boulders | `Stonebrook/art_manifest.json` |
| `MI_Stonebrook_Linen` | cloth: bedding, sacks, covers | `Stonebrook/art_manifest.json` |
| `MI_Prop_Linen` | Undyed woven linen for mattress ticking, pillowcases and woven stripes. Uses the town Linen tiles at 40 cm with clear dirt and moss masks. | `PhotorealPass/Props/manifest.json` |
| `MI_Prop_Hessian` | Undyed jute for grain and feed sacks. Tile the weave every 30 cm. | `PhotorealPass/Props/manifest.json` |
| `MI_Prop_Hessian_Red` | Madder stripes on the same woven jute | `PhotorealPass/Props/manifest.json` |
| `MI_Prop_Wicker` | Split cane for baskets, with the shared Thatch fibres running along each strip | `PhotorealPass/Props/manifest.json` |
| `MI_Stonebrook_WroughtIron` | iron: hoops, hinges, fittings, candle holders | `Stonebrook/art_manifest.json` |
| `MI_Stonebrook_Wicker` | wicker, woven straw, pastry crust | `Stonebrook/art_manifest.json` |
| `MI_Stonebrook_Soot` | soot and fire-blackened surfaces | `Stonebrook/art_manifest.json` |
| `MI_Stonebrook_Thatch` | roof thatch | `StonebrookExterior/exterior_manifest.json` |
| `MI_Stonebrook_OakLeaf` | leaf cards, grass blades | `StonebrookExterior/exterior_manifest.json` |
| `MI_Stonebrook_Meadow` | meadow ground (tiling) | `StonebrookExterior/exterior_manifest.json` |
| `MI_Stonebrook_Earth` | earth paths (tiling) | `StonebrookExterior/exterior_manifest.json` |
| `MI_Fields_StreamWater` | field stream and the Stonebrook440 shallow water variant, shared 256 px BC/N/ORM. The trough also samples the shared 1024 px environment water normal. | `StonebrookFields/art_manifest.json` and `Stonebrook440/art_manifest.json` |
| `MI_S440_WornIron` | tyre, straps, axle and rivets. Exterior finish using the shared Stonebrook WroughtIron BC/N/ORM maps. | `Stonebrook440/art_manifest.json` |
| `MI_S440_WorkedOak` | trough boards, wheelbarrow tray, braces, wheel and grips. Shared OakLonggrain2m 1024 px BC/N/ORM with wear and water stains in UV1. | `Stonebrook440/art_manifest.json` |
| `MI_Shared_Ground_Meadow` | tiling meadow for distant terrain, 1.25 m repeat | [Vista ground](Stonebrook/Refinements/SharedStonebrookVistaV1/SharedGroundV1/native_contract_v2.json) |
| `MI_Shared_Ground_WetBank` | tiling shoreline soil, 2 m repeat | [Vista ground](Stonebrook/Refinements/SharedStonebrookVistaV1/SharedGroundV1/native_contract_v2.json) |
| `MI_Shared_Ground_Water` | still opaque water for distant terrain, 2 m repeat | [Vista ground](Stonebrook/Refinements/SharedStonebrookVistaV1/SharedGroundV1/native_contract_v2.json) |
| `MI_Shared_Ground_ReedLeaf` | two-sided opaque blades using the shared willow leaf textures | [Vista ground](Stonebrook/Refinements/SharedStonebrookVistaV1/SharedGroundV1/native_contract_v2.json) |
| `MI_Shared_OakLonggrain2m` | reusable oak timber, planks and boards | `SharedMaterials/manifest.json` |
| `MI_Shared_OakEndgrain2m` | reusable oak cut ends and pegs | `SharedMaterials/manifest.json` |
| `MI_Shared_LimePlaster2m` | reusable lime plaster infill | `SharedMaterials/manifest.json` |
| `MI_Shared_ThornBark2m` | reusable thorny shrub bark, 2m tiling; source candidate, native pending | `SharedMaterials/manifest.json` |
| `MI_Shared_BroadleafTrimV1` | reusable broadleaf trim, nominal 0.12m blade; source candidate, native pending | `SharedMaterials/manifest.json` |
| `MI_Veg_PineBark` | photoreal pass vegetation: pine bark (three V bands: base, trunk, limb) | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_PineBarkDry` | photoreal pass vegetation: dry/dead pine bark | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_OakBark` | photoreal pass vegetation: oak bark | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_WillowBark` | photoreal pass vegetation: willow bark | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_Shrub` | Four shrubs from sequence 179 use the same 2048 px T_Veg_Shrub BC/N/ORM/SSS atlas. Ovate and lobed sprays occupy separate rows. | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_DarkBark` | photoreal pass vegetation: dark dead-tree bark | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_CharredBark` | photoreal pass vegetation: burnt bark | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_FrostBark` | photoreal pass vegetation: frosted bark | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_PineNeedles` | photoreal pass vegetation: pine needle sprays (masked, two-sided foliage, _SSS) | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_PineNeedlesDry` | photoreal pass vegetation: dry pine needle sprays (masked, two-sided foliage, _SSS) | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_OakLeaves` | photoreal pass vegetation: oak leaf clusters (masked, two-sided foliage, _SSS) | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_WillowLeaves` | photoreal pass vegetation: willow leaf curtains (masked, two-sided foliage, _SSS) | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_Understory` | photoreal pass vegetation: understory leaves (masked, two-sided foliage, _SSS) | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_GroundCover` | photoreal pass vegetation: grass, weeds, flowers, mushrooms atlas (masked, two-sided foliage, _SSS) | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_Deadwood` | photoreal pass vegetation: stumps, logs, branches: weathered bark and wood | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Veg_DeadwoodEnd` | photoreal pass vegetation: sawn and broken wood ends | `PhotorealPass/Vegetation/manifest.json` |
| `MI_Linen_Madder` | madder red cloth with saffron trim for standards and hangings on the shared Linen tiles | `PhotorealPass/Standards/manifest.json` |
| `MI_ShopSign_Oak` | brackets, ironwork and trim on the shared OakWeathered tiles | `PhotorealPass/ShopSigns/manifest.json` |
| `MI_ShopSign_Healer` | red healer cross on the shared OakWeathered tiles | `PhotorealPass/ShopSigns/manifest.json` |
| `MI_ShopSign_Trade` | ochre trade badge on the shared OakWeathered tiles | `PhotorealPass/ShopSigns/manifest.json` |
| `MI_ShopSign_Fish` | blue fish relief on the shared OakWeathered tiles | `PhotorealPass/ShopSigns/manifest.json` |
| `MI_ShopSign_Ale` | amber tankard relief on the shared OakWeathered tiles | `PhotorealPass/ShopSigns/manifest.json` |
| `MI_Struct_OakDark` | dark joists, piles and rail posts in the shared OakWeathered set | `PhotorealPass/Structures/Misc/manifest.json` |
| `MI_Struct_OakWeathered` | exposed planks and braces in the shared OakWeathered set | `PhotorealPass/Structures/Misc/manifest.json` |
| `MI_S440_Cordwood` | Bark and riven faces of split timber, poles and branches. Shared Vegetation Deadwood BC/N/ORM, with UV1.U controlling weathering. | [Vegetation](PhotorealPass/Vegetation/manifest.json) |
| `MI_S440_CutEnds` | Sawn cross sections of rounds, wedges and poles. Shared Vegetation DeadwoodEnd BC/N/ORM, with UV1.U controlling weathering. | [Vegetation](PhotorealPass/Vegetation/manifest.json) |
| `MI_S440_Thatch` | Rounded eaves and pitched roofs. The repeating 2 m T_S440_Thatch courses carry fine 1.08 m Structures Thatch fibres. | [Fieldstone house](Stonebrook440/README.md), [Thatch set](PhotorealPass/Structures/Sets/Thatch/set.json) |
| `MI_S440_Rubble` | Lime mortar, sills, chimney blocks and coursed stone. T_S440_Rubble repeats at 2.4 × 4.8 m with Structures FieldBoulder grain. | [House surfaces](Stonebrook440/art_manifest.json), [FieldBoulder set](PhotorealPass/Structures/Sets/FieldBoulder/set.json) |
| `MI_S440_WeatheredOak` | Planked doors, lintels and casement frames. T_S440_WeatheredOak and shared OakLonggrain2m run along the board. | [House surfaces](Stonebrook440/art_manifest.json) |
| `MI_S440_LeadedGlass` | Casements with 12 × 16 cm crown glass diamonds and lead strips on the repeating 48 cm T_S440_LeadedGlass BC/N/ORM set. | [House surfaces](Stonebrook440/art_manifest.json) |
| `MI_S440_FieldStraw` | Cut straw, loose stems and sisal bindings. Shares the Structures Thatch BC/N/ORM maps with roofs and rope. UV1.U controls fibre brightness. | [Thatch set](PhotorealPass/Structures/Sets/Thatch/set.json) |
| `MI_Struct_Rope` | wound rope and lashings using the shared Thatch set | `PhotorealPass/Structures/Misc/manifest.json` |
| `MI_Charred_Shoring` | burnt posts, passage lining and iron pins, shared OakWeathered set | `PhotorealPass/SecretPassage/manifest.json` |
| `MI_Ash_Bank` | scorched soil and broken stones, shared FieldBoulder set | `PhotorealPass/SecretPassage/manifest.json` |
| `M_Passage_Descent` | continuation of timber stairs below an uncut ground surface, shared procedural stairwell | `PhotorealPass/SecretPassage/manifest.json` |
| `MI_Shaft_Shadow` | deep shadow in timber shafts, shared FieldBoulder set | `PhotorealPass/SecretPassage/manifest.json` |
| `MI_Briar_Bark` | fluted dark canes using the shared OakWeathered texture set | `PhotorealPass/Briar/manifest.json` |
| `MI_Briar_Thorn` | young spurs with a worn tip using the same OakWeathered set | `PhotorealPass/Briar/manifest.json` |
| `MI_Fissure_Oak` | split floorboards and splinters using the shared OakWeathered set | `PhotorealPass/Fissures/manifest.json` |
| `MI_Fissure_Shale` | eroded earth and exposed stone using the shared FieldBoulder set | `PhotorealPass/Fissures/manifest.json` |
| `M_Fissure_Depth` | view-dependent depth between two ragged edges using the cross section UVs | `PhotorealPass/Fissures/manifest.json` |
| `MI_Sinkhole_Shale` | fractured lips around ground openings, shared 2 m FieldBoulder set | `PhotorealPass/Sinkhole/manifest.json` |
| `M_Sinkhole_Depth` | rock walls below openings with a view-dependent depth effect, procedural without a texture | `PhotorealPass/Sinkhole/manifest.json` |
| `MI_Outcrop_Granite` | cool fractured granite using the shared FieldBoulder set | `PhotorealPass/Outcrops/manifest.json` |
| `MI_Outcrop_Lichen` | weathered rock with green-grey lichen on lower faces, shared FieldBoulder set | `PhotorealPass/Outcrops/manifest.json` |
| `MI_Escarpment_Sandstone` | weathered gravel-edge ledges with darker beds and pale lips, shared FieldBoulder textures | `PhotorealPass/Escarpment/manifest.json` |
| `MI_Windemere_Ochre` | iron-stained rock and dark fracture faces, shared FieldBoulder textures | `PhotorealPass/Windemere/manifest.json` |
| `MI_Windemere_Granite` | grey marsh granite with a moss band, shared FieldBoulder textures | `PhotorealPass/Windemere/manifest.json` |
| `MI_Windemere_Siltstone` | bedded slab with pale veins, shared FieldBoulder textures | `PhotorealPass/Windemere/manifest.json` |
| `MI_Fish_PR` | wet silver flanks and fins, shared by the jumping and resting trout | `PhotorealPass/Unclaimed/fish/Fish/manifest.json` |
| `MI_Fish_Gold_PR` | Koka beach trout with a gold tint on the same texture set | `PhotorealPass/Unclaimed/fish/Fish/Export/manifest.json` |
| `M_TroutFoam_PR` | wet ripple crests and beads using vertex colour | `PhotorealPass/Unclaimed/fish/Fish/Export/manifest.json` |
| `M_Hellfire_Flow` | lava beds with moving hot seams under the shared LavaCrust texture set | `PhotorealPass/Lava/manifest.json` |
| `MI_Hellfire_Basalt` | jointed lava columns, broken slopes and basalt walls using the shared 2 m FieldBoulder set | `PhotorealPass/Basalt/manifest.json` |
| `MI_Struct_CastleAshlar` | castle walls, towers, gatehouse, stone bridge and dressed abbey arch | `PhotorealPass/Structures/Sets/CastleAshlar/set.json` |
| `MI_Cave_Shale` | cave rock faces, shared 2 m FieldBoulder tiles with weathering from vertex colours | `PhotorealPass/Caverns/manifest.json` |
| `MI_Seashell_Conch_PR` | Banded ivory, chestnut and salmon throat for the two spiral shells. Both use T_Seashell_Conch_PR BC/N/ORM at 1024 px. | `PhotorealPass/Unclaimed/seashell_conch/Strand/manifest.json` |
| `MI_Scatter_BeachPebbles` | photoreal pass beach pebble clusters | `PhotorealPass/Terrain/manifest.json` |
| `MI_Scatter_Pebbles` | photoreal pass pebble clusters | `PhotorealPass/Terrain/manifest.json` |
| `MI_Wall_DungeonMasonry` | photoreal pass dungeon wall modules (masonry, damp blend by vertex colour) | `PhotorealPass/WallKits/manifest.json` |
| `MI_Wall_Plaster` | photoreal pass interior wall modules: lime plaster, fallen-plaster blend by vertex colour B, damp (R) and soot (G) | `PhotorealPass/WallKits/manifest.json` |
| `MI_Wall_Timber` | photoreal pass interior wall modules: timber frame, limewash (B), handling (R) and soot (G) by vertex colour | `PhotorealPass/WallKits/manifest.json` |
| `MI_Wall_Ivy` | photoreal pass dungeon wall ivy cards (masked, two-sided; the ivy module is interim and not imported yet) | `PhotorealPass/WallKits/manifest.json` |
| `MI_Env_Terrain_EarthLane` | Worn tracks for the 8 × 2 m path kit. Uses the EarthPath and MeadowTurf layers of `MI_Env_Terrain_EarthWorn` with the repeating 128 px `T_Env_LaneWeights` mask. | [Layer weights](../../Scripts/lane_weights.py) and [material import](../../Scripts/import_lane.py) |
| `MI_Env_Terrain_<Layer>` | photoreal pass ground: one instance of the master terrain material per layer of `PhotorealPass/Environment/terrain_layers.json` (MeadowTurf, EarthPath, PondMud, ...), plus `MI_Env_Terrain_EarthWorn` and `MI_Env_Terrain_Backdrop` | `PhotorealPass/Terrain/manifest.json` |
| `M_Env_Water`, `M_Env_WaterShore`, `M_Env_WaterFlat` | photoreal pass water (single-layer water for ponds, shore-aware greybox water, opaque fallback) | `Scripts/import_environment_materials.py` |

| Material | Use | Defined in |
|---|---|---|
| `MI_Shared_FieldstoneSeed2m` | modeled stone blocks with portable stable variation | `SharedMaterials/manifest.json` |
| `MI_Shared_FieldstoneWall2m` | continuous generic fieldstone wall surfaces | `SharedMaterials/manifest.json` |
| `MI_Shared_WeatheredTimber2m` | weathered long/endgrain timber variants | `SharedMaterials/manifest.json` |
| `MI_Shared_IronLead2m` | forged iron and lead sheet variants | `SharedMaterials/manifest.json` |
| `MI_Shared_LimeMortarSoot2m` | tintable mortar, bedding and soot variants | `SharedMaterials/manifest.json` |
| `MI_Shared_DressedReed2m` | dressed reed/thatch surfaces | `SharedMaterials/manifest.json` |
| `MI_Shared_ThinWavyGlass2m` | physical 2 m thin wavy glass; native closed-pane policy pending review | `SharedMaterials/manifest.json` |
| `MI_Shared_LimeMortar2m` | reusable lime mortar and masonry backing | `SharedMaterials/manifest.json` |
| `MI_Shared_Soot2m` | reusable soot, carbonized fuel and fire-exposed lining | `SharedMaterials/manifest.json` |
| `MI_Shared_FieldstoneCoursed2m` | reusable continuous coursed fieldstone masonry | `SharedMaterials/manifest.json` |
| `MI_Shared_FiredClay2m` | reusable joint-free fired clay with generic soot coverage | `SharedMaterials/manifest.json` |
| `MI_Shared_FiredClayMasonry2m` | reusable coursed fired-clay masonry with generic soot coverage | `SharedMaterials/manifest.json` |


The [vista ground texture sets](Stonebrook/Refinements/SharedStonebrookVistaV1/SharedGroundV1/Textures) use `T_Shared_Ground_{Meadow,WetBank,Water}` at 2048 px and `T_Shared_Willow_Leaf` at 1024 px. Each has BC, N and ORM maps. The source normals include bump strength. Flip green on import and use strength 1. The [source handoff](Stonebrook/Refinements/SharedStonebrookVistaV1/SharedGroundV1/HANDOFF.md) records the outstanding native material comparisons.

The architectural roles use `ArchitecturalSurfaces2mV1`; the three direct mineral/masonry roles `LimeMortar2m`, `Soot2m` and `FieldstoneCoursed2m` use `MineralMasonry2mV1`. The fired-clay roles use `FiredClay2mV1`; their standard vertex-color alpha controls soot coverage while surface opacity remains1. Multi-variant parents use explicit ordinary UV/color selectors declared in the library; no house-position lookup or prop UV atlas is permitted. Source registration grants no native or final appearance approval.

The derived shared camera variants `MI_Shared_OakLonggrain2m_CameraMasked`, `MI_Shared_OakEndgrain2m_CameraMasked` and `MI_Shared_LimePlaster2m_CameraMasked` use those same three texture sets and the existing opacity/shadow convention. Native import and final camera alias activation remain separate review gates.

The tiling terrain and building sets of `SharedMaterials/manifest.json` (when that library is published) join as `MI_Shared_<Name>` (`MI_Shared_CobbleStreet`, `MI_Shared_TimberPlanks`, ...); the checker accepts exactly the names that manifest lists.

A photoreal pass source manifest may carry a `material_exception` (a non-empty reason) on an asset whose bake needs a private material; `Scripts/art_standard_check.py` then reports that asset's non-library materials as a note, not a violation. Use it sparingly and say why.

Every library material is a BC/N/ORM set (ORM: R occlusion, G roughness, B metallic; OpenGL normal, flipped green on import), 1024 px per 2 m of surface for tiling sets.

## 3. Triangle budgets

LOD0 triangles per asset, after export, per class from CONVENTIONS.md (the photoreal props already follow the same pair: soft 6,000, hard 20,000). Above the **hard cap** is a violation; between the **soft target** and the hard cap is a warning to justify in the asset's notes.

| Class | Soft target | Hard cap | Note |
|---|---:|---:|---|
| `prop_small` | 1,500 | 5,000 | under 0.6 m: candles, pies, cups, tools |
| `prop` | 6,000 | 20,000 | barrels, furniture, sacks, boulders |
| `prop_large` | 20,000 | 60,000 | fireplaces, wells, fence runs, carts |
| `foliage` | 8,000 | 25,000 | trees and plants; LOD0-LOD2 required |
| `kit_wall` | 2,500 | 8,000 | grid wall modules |
| `kit_floor` | 1,000 | 4,000 | floor modules, paths, decals, screen-fitted ground chunks |
| `kit_ceiling` | 1,000 | 4,000 | ceiling modules |
| `kit_piece` | 3,000 | 10,000 | doorways, posts, debris, other modular pieces |
| `door` | 4,000 | 12,000 | hinged leaves |
| `building` | 60,000 | 200,000 | whole buildings |
| `weapon` | 3,000 | 8,000 | held items |
| `character_hero` | 40,000 | 70,000 | Dink; LOD0-LOD3 required |
| `character_humanoid` | 20,000 | 35,000 | NPCs; LOD0-LOD3 required |
| `creature_quadruped` | 15,000 | 30,000 | pigs, dogs; LOD0-LOD2 required |
| `creature` | 25,000 | 60,000 | ducks, pillbugs, slimes, dragons; LOD0-LOD2 required |

## 4. Texture resolution

Largest texture edge per class, in pixels, from CONVENTIONS.md. Hero props (placed once or bound by origin) may use 2048; a prop that dresses a family across the world (a `families.json` row: small scatter repeated hundreds of times) is capped at 1024. Library sets are shared and count once.

| Class | Max edge | Max edge as family scatter | Texel density (px/m) |
|---|---:|---:|---:|
| `prop_small` | 2048 | 1024 | 1024 |
| `prop` | 2048 | 1024 | 512 |
| `prop_large` | 4096 | 2048 | 256 |
| `foliage` | 2048 | 2048 | trim sheet |
| `kit_wall` | 4096 | 4096 | trim sheet / 1024 per 2 m tiling |
| `kit_floor` | 4096 | 4096 | trim sheet / 1024 per 2 m tiling |
| `kit_ceiling` | 4096 | 4096 | trim sheet / 1024 per 2 m tiling |
| `kit_piece` | 4096 | 4096 | trim sheet |
| `door` | 2048 | 2048 | 512 |
| `building` | 4096 | 4096 | 256 |
| `weapon` | 2048 | 2048 | 1024 |
| `character_hero` | 4096 | 4096 | 1024 |
| `character_humanoid` | 4096 | 4096 | 1024 |
| `creature_quadruped` | 2048 | 2048 | 512 |
| `creature` | 4096 | 4096 | 512 |

A source texture larger than its class cap may ship when the importer caps it: list the set in `Content/Dink/Data/Art/texture_import_caps.json` (file-name part -> max edge). `Scripts/import_photoreal_art.py` applies it as the texture's maximum size and `Scripts/art_standard_check.py` counts the capped size; the source file stays as delivered.

## 5. Family binding

- **Authored screen architecture with no original sprite counterpart:** an explicit source record `authored_architecture: {"screens": [1], "purpose": "exposed interior roof adaptation"}` may replace a sprite-family declaration only for `kit_ceiling`, `kit_wall` or `kit_piece`. `screens` must be a nonempty unique list of positive integer screen IDs and `purpose` a nonempty description. Every actual runtime use of that mesh must be a direct `elements[].mesh` reference in a `dink-art/1` manifest on a declared screen, with no context, family, replacement, asset-list or different-screen uses. Missing/conflicting declarations do not qualify. Props and name-only matches never qualify. This exemption only addresses family identity; shared materials, triangle/texture caps, gameplay and collision rules still apply.

- **Every delivered mesh declares the sprite family or families it dresses.** A family is an original sprite sequence, written as the audit writes it (`173 bonuses/barrels/barel-`, the `dink.ini` number and path), or a class id from the data repo's `tools/data/sprite_classes.csv` (`barrel`, `tree_pine_large`). The declaration is a `families` list on the asset's entry in its source manifest, or a row in `Content/Dink/Data/Art/families.json` naming the mesh. A mesh with neither is a violation once it is imported under `Content/Dink`.
- **Exempt:** screen-fitted terrain that exists for one screen only: meshes named `SM_<Area>_<screen>_{Land,Bank,Water}_*`, `SM_Vista*`, `SM_Ground_*` and `SM_Path_*`. They dress that screen's ground.
- **Frame-specific tableware** uses `class_blocker: true` to retain the original class variant’s player hull and yaw at the card origin. The option is for a single frame mesh with a plain, unscaled class fallback at the card. Keep the fallback and its variants in order. The placement offsets on these frame rows affect the visible mesh only. See [Pottery](Pottery/README.md).

- **`families.json` binds a family to one mesh** for every greybox placement that no origin or screen binding handles. A class row wins over a sequence row. Rows: `family`, `mesh` (`/Game/Dink/...`), `fit` (default and normal choice `none`: the mesh's authored real size, standing at the card's ground point; opt-in only: `footprint`, uniform scale to fit the layout-scaled sprite card's width and height, and `height`, to the card's height), `yaw_from_sprite` (default false: a stable per-origin yaw; true: the mesh front faces the sprite's view), optional `scripted` (true: also dress placements with a script; default false, so scripted variants stay distinct), `note`.
- **Bind only what reads right.** A family is bound to a mesh only when the mesh is that thing at that silhouette. A boulder is not pebbles, a chair is not a stool, a leafy oak is not a dead tree, a wicker basket is not a grave: leave those unbound and say so in the row notes of the nearest bound family.
- **Precedence.** Origin bindings (`replacements`, `hide_origins`, `hide_origins_by_vision`, `warp_overrides`, creature and character `placements`) and screen dressing (`hide_screen_visuals`, `authored_collision_screens`, any manifest with `elements`) win over a family row. The family layer only touches what is still greybox.
- **Visual only.** A family mesh has no collision and no navigation effect; the placement keeps its hardbox, its origin ID and its script, and is never tagged `DinkAuthoredArt` (which switches gameplay to authored geometry).

## 6. Delivery checklist

1. Source manifest entry: class, `dimensions_m`, materials (library names), `families`.
2. Export manifest (`Export/manifest.json` from `dink.py export_ue`) or export report with LOD0 triangles and texture sizes.
3. `python3 -I Scripts/art_standard_check.py` passes for the asset.
4. A `families.json` row if the mesh should dress its family across the world; `python3 -I Scripts/art_coverage.py` shows what it turned final.
