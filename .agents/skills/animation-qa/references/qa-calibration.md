# Calibrating Motion QA Tolerances

Never apply fixed arbitrary pixel or stud thresholds blindly across every creature and camera framing. Scale tolerances inside `motion_qa.QATolerances` using four episode parameters:

| Parameter | Default (Teen R6, `30 fps`, `H=4.0`) | How to scale |
| --- | --- | --- |
| `rig_height` (`H`) | `2.6` Three.js block avatar / `5.0` Roblox R6 | All spatial thresholds (`max_root_speed_per_h`, `max_foot_slide_h`, `max_float_h`, `max_penetration_h`) multiply automatically by `rig_height` so giant or tiny creatures keep fair bounds. |
| `max_root_speed_per_h` | `4.2 H/s` (walk/sprint range) | Lower to `1.8 H/s` for slow stalking creatures; raise to `6.5 H/s` for supernatural lunges or pounces. |
| `max_joint_vel_deg_s` | `540 deg/s` | Tight close-ups (`head >= 30%`) reveal jitter more strongly — tighten to `360 deg/s`; fast slap/impact beats should carry `impact=True`. |
| `max_foot_slide_h` | `0.045 H` per sample step | Keep tight (`<= 0.03 H`) on floor close-ups showing shoes/slippers/paws; allow up to `0.07 H` on distant wides or slipping ice/mud actions. |
| `max_static_seconds` | `3.0s` | Lower to `1.5s` during active action scenes; rely on explicit `hold=(start, end)` tags for intentional dread freezes so dead frames never slip through unflagged. |
| **Frame sample step (`dt`)** | `1/30 s` (`0.0333s`) | Capture motion previews at full `30 fps` (for `2-5s` slices) when hunting stutters/sliding; coarse `4-6 fps` sampling hides interpolation snaps! |
