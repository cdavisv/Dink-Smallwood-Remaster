"""Chipped sandstone lips, bedded fracture planes and shallow scree on the original small ridges."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from stone_shelves import build

build(ROOT,'SM_LowCliff','Sandstone texture set in PhotorealPass/Escarpment/manifest.json.','MI_Escarpment_Sandstone',rounded=True)
