"""Larger sandstone beds, granite along the snow and basalt above the chasm."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from stone_shelves import build

build(ROOT,'SM_Scarp','Installed materials from the Escarpment, Outcrops and Basalt kits.')
