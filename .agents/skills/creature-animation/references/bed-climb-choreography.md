# Reference Breakdown: 12-Stage Surface Climb (Bed / Desk / Ledge)

Reusable general-purpose climb template implemented in `src/motion.py` (`creature_climb_surface`) across `~1.80s` (`54 frames` at `30 fps`), keeping physical contacts valid on every frame without clipping through frames or mattresses.

| Stage | Window (`30 fps`) | Articulated joints & overlap | Planted contacts & weight transfer | Root behavior |
| --- | --- | --- | --- | --- |
| **1. Crouch beneath** | `0-4f` | Torso low under rail (`hip_y` low), knees folded | Both paws & hind feet planted on floor `y=0` | Held steady under frame clearance |
| **2. Raise head & lock target** | `4-8f` | `Neck` pitches upward `-46..-58 deg`; shoulders stay down (`+3f` lag behind head) | Weight centered on floor (`4` points down) | Still under bed |
| **3. Shift weight backward** | `8-12f` | Torso rocks back slightly (`-12 deg` delta), hind legs compress to free front chest | Weight shifts onto hind feet + right paw; **left paw unweights** | Slight `-Z` anticipation gather |
| **4. Extend first arm** | `12-18f` | Left shoulder swings along outer arc clear of mattress rail (`118 deg`), elbow slightly bent | Right paw + hind feet brace load | Begins small forward lean (+`Y` lift) |
| **5. Plant first paw on top** | `18-20f` | Left paw sets firmly flat on mattress top (`y=surface_h`) **without passing into sheet** | **Left paw LOCKED** on mattress; brief `2f` grip settle | Hold contact crisp |
| **6. Shift weight to top arm** | `20-26f` | Torso twists `-10 -> +8 deg` loading left shoulder | Load transfers from floor onto planted left paw | Root follows upward + forward pull |
| **7. Pull torso upward** | `26-34f` | Left arm pulls back down toward chest as torso clears top lip (`+2f` head lag) | Left paw stays fixed at world surface XZ | Root rises up to ~62% height |
| **8. Bring second arm up** | `30-38f` (overlaps 7) | Right shoulder sweeps out cleanly over edge and plants opposite paw on mattress | **Both front paws LOCKED** on mattress | Torso levels out onto bed plane |
| **9. Drag hindquarters up** | `38-46f` | Alternating hip pulls clear legs cleanly over footboard/side rail; spine curves | Front paws bear 85% weight; hind feet step up | Root slides onto mattress center |
| **10. Settle into crouch** | `46-50f` | Minor `5%` downward dip (`ease_out_back`) into wide-based crouch (`hip_y` settled) | All 4 contacts planted on top surface | Stops cleanly on bed |
| **11. Track threat** | `48-54f` (overlaps 10) | `Neck` rotates smoothly toward the target while body holds locked crouched stillness (zero torso drift) | Contacts locked steady | Zero float |
| **12. Transition** | `>= 54f` | Blend cleanly (`0.16s` `smoothstep`) into `shock_freeze`, a reach, or `creature_stalk` | Re-weight before lifting either paw | Ready for next beat |
