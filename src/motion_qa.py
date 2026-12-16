"""Automated Motion QA analyzer for OpenGL (`motion.py`) and Roblox Studio (`roblox_motion.luau`) captures."""
import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sys

from PIL import Image, ImageChops, ImageDraw, ImageStat


def _dist(a: list[float], b: list[float]) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def _max_joint_delta_deg(ja: dict, jb: dict) -> float:
    best = 0.0
    for k, va in ja.items():
        if k not in jb:
            continue
        vb = jb[k]
        if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
            best = max(best, abs(va - vb))
        elif isinstance(va, list) and isinstance(vb, list):
            for x, y in zip(va, vb):
                d = abs(((y - x + 180.0) % 360.0) - 180.0)
                best = max(best, d)
    return best


@dataclass(frozen=True)
class QATolerances:
    """Scale-calibrated and frame-rate-calibrated tolerances (never arbitrary universal pixels)."""
    max_root_speed_per_h: float = 4.2       # rig heights per second (non-cut)
    max_joint_vel_deg_s: float = 540.0      # degrees/sec per joint (non-cut, non-impact)
    max_joint_accel_deg_s2: float = 6500.0  # angular acceleration spike limit
    max_foot_slide_h: float = 0.045         # fraction of rig_height per step while planted
    max_float_h: float = 0.08               # fraction of rig_height above floor when planted
    max_penetration_h: float = 0.04         # fraction of rig_height below floor_y
    min_articulation_deg: float = 1.2       # min limb change when root translates >= 0.2*rig_height
    max_static_seconds: float = 3.0         # max untagged completely static stretch


def analyze_telemetry(data: dict, tol: QATolerances | None = None) -> dict:
    """Inspect sampled rig/joint telemetry for defects while respecting intentional cuts, holds, and impacts."""
    cfg = tol or QATolerances()
    samples = data.get('samples', [])
    rig_h = max(0.5, float(data.get('rig_height', 4.0)))
    floor_y = float(data.get('floor_y', 0.0))
    rig_name = data.get('rig_name', 'rig')
    findings: list[dict] = []

    def add(severity: str, kind: str, t: float, detail: str):
        findings.append({'severity': severity, 'kind': kind, 't': round(float(t), 4), 'rig': rig_name, 'detail': detail})

    if len(samples) < 2:
        add('error', 'insufficient_samples', 0.0, f'Expected >= 2 telemetry samples, got {len(samples)}')
        return {'ok': False, 'rig': rig_name, 'sample_count': len(samples), 'findings': findings}

    # Pre-check floor contact errors on single samples
    for s in samples:
        for key in ('contacts', 'joints'):
            if isinstance(s.get(key), list):  # Luau encodes an empty table as []
                s[key] = {}
        t = float(s['t'])
        for cname, cmeta in s.get('contacts', {}).items():
            pos = cmeta.get('pos')
            if not pos:
                continue
            y = float(pos[1])
            support = float(cmeta.get('surface_y', floor_y))  # a bed or ledge replaces the floor for this contact
            if y < support - cfg.max_penetration_h * rig_h:
                add('error', 'ground_penetration', t, f'{cname} y={y:.3f} below surface {support:.3f}')
            if cmeta.get('planted') and y > support + cfg.max_float_h * rig_h:
                add('warn', 'floating_planted_contact', t, f'{cname} marked planted at y={y:.3f} above surface {support:.3f}')

    prev_joint_vel = None
    static_start = None
    max_ang_vel = 0.0
    max_root_vel = 0.0

    for idx in range(1, len(samples)):
        prev = samples[idx - 1]
        cur = samples[idx]
        t0, t1 = float(prev['t']), float(cur['t'])
        dt = max(1e-4, t1 - t0)

        if cur.get('cut'):
            prev_joint_vel = None
            static_start = None
            continue

        root_disp = _dist(prev['root_pos'], cur['root_pos'])
        root_vel = root_disp / dt
        max_root_vel = max(max_root_vel, root_vel)
        if root_vel > cfg.max_root_speed_per_h * rig_h and not cur.get('impact'):
            add('error', 'root_teleport', t1, f'Root moved {root_disp:.3f} units in {dt:.3f}s ({root_vel / rig_h:.2f} H/s)')

        ang_delta = _max_joint_delta_deg(prev.get('joints', {}), cur.get('joints', {}))
        ang_vel = ang_delta / dt
        max_ang_vel = max(max_ang_vel, ang_vel)

        if ang_vel > cfg.max_joint_vel_deg_s and not cur.get('impact'):
            add('error', 'pose_snap', t1, f'Joint snapped {ang_delta:.1f} deg in {dt:.3f}s ({ang_vel:.0f} deg/s)')

        if cur.get('impact'):
            prev_joint_vel = None
        elif prev_joint_vel is not None and not prev.get('impact'):
            accel = abs(ang_vel - prev_joint_vel) / dt
            if accel > cfg.max_joint_accel_deg_s2:
                add('warn', 'acceleration_spike', t1, f'Angular acceleration spike {accel:.0f} deg/s^2')
            prev_joint_vel = ang_vel
        else:
            prev_joint_vel = ang_vel

        # Detect rigid-body PivotTo movement (root translates without limb articulation)
        if root_disp > 0.12 * rig_h and ang_delta < cfg.min_articulation_deg:
            add('error', 'rigid_root_motion', t1, f'Root displaced {root_disp:.3f} with only {ang_delta:.2f} deg joint articulation')

        # Detect foot/paw sliding while planted
        for cname, c_cur in cur.get('contacts', {}).items():
            c_prev = prev.get('contacts', {}).get(cname)
            if c_prev and c_cur.get('planted') and c_prev.get('planted'):
                xz_prev = [c_prev['pos'][0], c_prev['pos'][2]]
                xz_cur = [c_cur['pos'][0], c_cur['pos'][2]]
                slide = _dist(xz_prev, xz_cur)
                if slide > cfg.max_foot_slide_h * rig_h:
                    add('error', 'foot_sliding', t1, f'{cname} slid {slide:.3f} units while planted')

        # Detect unintended frozen stretches (when not tagged hold=True)
        root_rot_delta = _dist(prev.get('root_rot', [0, 0, 0]), cur.get('root_rot', [0, 0, 0]))
        is_moving = (root_disp > 0.002 * rig_h) or (root_rot_delta > 0.2) or (ang_delta > 0.15)
        if is_moving or cur.get('hold'):
            static_start = None
        else:
            if static_start is None:
                static_start = t0
            elif (t1 - static_start) > cfg.max_static_seconds:
                add('warn', 'unintended_freeze', t1, f'No root or joint motion for {t1 - static_start:.2f}s without hold tag')
                static_start = t1  # warn once per window

    errors = sum(1 for f in findings if f['severity'] == 'error')
    return {
        'ok': errors == 0,
        'rig': rig_name,
        'sample_count': len(samples),
        'error_count': errors,
        'warning_count': len(findings) - errors,
        'max_root_vel_H_s': round(max_root_vel / rig_h, 3),
        'max_joint_vel_deg_s': round(max_ang_vel, 1),
        'findings': findings,
    }


def analyze_frames(frames_dir: Path, *, strip_out: Path | None = None) -> dict:
    """Check rendered preview frames for duplicate freezes and single-frame lighting/warm-up flashes."""
    paths = sorted([p for p in frames_dir.iterdir() if p.suffix.lower() in ('.png', '.jpg', '.jpeg')])
    if len(paths) < 2:
        return {'ok': False, 'frame_count': len(paths), 'findings': [{'severity': 'error', 'kind': 'insufficient_frames', 'detail': 'Need >= 2 image frames'}]}

    imgs = [Image.open(p).convert('RGB') for p in paths]
    lumas = [ImageStat.Stat(im.convert('L')).mean[0] for im in imgs]
    findings: list[dict] = []

    for i in range(1, len(imgs)):
        diff = ImageChops.difference(imgs[i - 1].resize((160, 284)), imgs[i].resize((160, 284)))
        mean_diff = sum(ImageStat.Stat(diff).mean) / 3.0
        if mean_diff < 0.08:
            findings.append({'severity': 'warn', 'kind': 'duplicate_frame', 'frame': paths[i].name, 'detail': f'Nearly identical to {paths[i - 1].name} (diff={mean_diff:.3f})'})

    # Detect single-frame warm-up or lighting spike relative to neighbors
    for i in range(1, len(lumas) - 1):
        nbr = 0.5 * (lumas[i - 1] + lumas[i + 1])
        if abs(lumas[i] - nbr) > 42.0:
            findings.append({'severity': 'error', 'kind': 'single_frame_flash', 'frame': paths[i].name, 'detail': f'Luma {lumas[i]:.1f} spikes against neighbors {nbr:.1f}'})

    strip_saved = None
    if strip_out is not None:
        pick = [imgs[round(i * (len(imgs) - 1) / max(1, min(7, len(imgs) - 1)))] for i in range(min(8, len(imgs)))]
        w, h = 216, 384
        sheet = Image.new('RGB', (len(pick) * w, h), (16, 18, 24))
        draw = ImageDraw.Draw(sheet)
        for idx, im in enumerate(pick):
            thumb = im.resize((w, h), Image.Resampling.LANCZOS)
            sheet.paste(thumb, (idx * w, 0))
            draw.rectangle((idx * w + 6, h - 26, idx * w + 86, h - 6), fill=(10, 12, 18))
            draw.text((idx * w + 10, h - 22), f'#{idx + 1}', fill=(255, 220, 120))
        strip_out.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(strip_out, quality=92)
        strip_saved = str(strip_out)

    errors = sum(1 for f in findings if f['severity'] == 'error')
    return {
        'ok': errors == 0,
        'frame_count': len(paths),
        'error_count': errors,
        'warning_count': len(findings) - errors,
        'strip_out': strip_saved,
        'findings': findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--telemetry', type=Path, help='JSON telemetry file exported by motion.py or roblox_motion.luau')
    parser.add_argument('--frames-dir', type=Path, help='Folder of sequential PNG/JPG preview frames')
    parser.add_argument('--strip-out', type=Path, help='Optional output contact sheet path for --frames-dir')
    parser.add_argument('--report-out', type=Path, help='Optional JSON report output path')
    parser.add_argument('--strict-warnings', action='store_true', help='Fail non-zero on warnings too')
    args = parser.parse_args(argv)

    if not args.telemetry and not args.frames_dir:
        parser.error('Pass at least one of --telemetry or --frames-dir')

    report: dict = {'ok': True}
    if args.telemetry:
        data = json.loads(args.telemetry.read_text(encoding='utf-8'))
        t_rep = analyze_telemetry(data)
        report['telemetry'] = t_rep
        report['ok'] = report['ok'] and t_rep['ok']
        print(f"TELEMETRY [{t_rep['rig']}]: {t_rep['sample_count']} samples | errors={t_rep['error_count']} warnings={t_rep['warning_count']} | max_root={t_rep['max_root_vel_H_s']} H/s max_joint={t_rep['max_joint_vel_deg_s']} deg/s")
        for f in t_rep['findings']:
            print(f"  [{f['severity'].upper()}] t={f['t']}s {f['kind']}: {f['detail']}")

    if args.frames_dir:
        f_rep = analyze_frames(args.frames_dir, strip_out=args.strip_out)
        report['frames'] = f_rep
        report['ok'] = report['ok'] and f_rep['ok']
        print(f"FRAMES [{args.frames_dir}]: {f_rep['frame_count']} frames | errors={f_rep.get('error_count', 0)} warnings={f_rep.get('warning_count', 0)}")
        for f in f_rep['findings']:
            print(f"  [{f['severity'].upper()}] {f.get('frame', '')} {f['kind']}: {f['detail']}")

    if args.report_out:
        args.report_out.parent.mkdir(parents=True, exist_ok=True)
        args.report_out.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')

    if not report['ok']:
        return 1
    if args.strict_warnings:
        warns = report.get('telemetry', {}).get('warning_count', 0) + report.get('frames', {}).get('warning_count', 0)
        if warns > 0:
            return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
