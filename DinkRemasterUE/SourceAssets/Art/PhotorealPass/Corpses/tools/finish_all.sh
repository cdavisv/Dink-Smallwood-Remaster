# finish_all.sh <folder with the original maps: pools/, corpse28/> [bodies]: pools, the two mothers, the blood on the other bodies
B=${2:-Corpse_Merchant Corpse_Merchant_Green Corpse_Maiden Corpse_Girl Corpse_Peasant}; cd "$(dirname "$0")/.."; O=$1; W=$(mktemp -d)
while read -r n rest; do [ -n "$n" ] && python3 tools/pool_finish.py $O/pools $n $n $rest; done < tools/pools.txt
for x in "Corpse_Mother 355 .22" "Corpse_Mother_Joppa 365 0"; do set -- $x; blender -b $1/SM_$1_PR.blend --python tools/corpse_parts.py -- $W/$1.npz >/dev/null 2>&1
 python3 tools/corpse_paint.py $W/$1.npz $O/corpse28/T_$1_PR_BC.png $O/corpse28/T_$1_PR_ORM.png $1/T_$1_PR_BC.png $1/T_$1_PR_ORM.png $2 $3; done
s=40; for n in $B; do s=$((s+1)); [ -f $n/SM_${n}_PR.blend ] || continue; blender -b $n/SM_${n}_PR.blend --python tools/corpse_parts.py -- $W/$n.npz >/dev/null 2>&1
 python3 tools/corpse_wet.py $W/$n.npz $O/corpse28/T_${n}_PR_BC.png $O/corpse28/T_${n}_PR_ORM.png $n/T_${n}_PR_BC.png $n/T_${n}_PR_ORM.png $s; done; rm -rf $W
