"""Complete the sequence 65 stream silhouettes for frames 2, 3 and 4."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'WaterPlants'))
from build import build

# Each group is a separate fan. Roots are in metres, followed by mature
# length, width, number of blades and the angle of the outer leaf.
FANS = {
    # Tall, forked central tuft flanked by two shorter shoots.
    2: [(-.012, .013, .57, .035, 6, 2.31),
        (-.131, -.046, .29, .033, 4, -.63),
        (.086, .003, .39, .029, 4, 1.44)],
    # The wide low patch has a shallow dip between dense outer crowns.
    3: [(-.333, .038, .29, .019, 9, 2.84),
        (-.215, -.037, .41, .022, 10, -.77),
        (-.051, .061, .32, .023, 8, 1.53),
        (.083, -.058, .23, .018, 7, 3.74),
        (.236, .018, .43, .025, 12, .46),
        (.375, -.042, .31, .019, 8, -1.39)],
    # One strongly upright fan above a bent, younger offshoot.
    4: [(.047, .016, .62, .048, 8, 1.39),
        (-.117, -.024, .24, .033, 4, 3.84)],
}

if __name__=='__main__':
    # Keep the tips of the shorter outer blades above the waterline.
    build(FANS, HERE, 'ShorePlants.blend', max_droop=1.94)
