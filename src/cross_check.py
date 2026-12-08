"""Cross-check Pass 1 / Pass 2 / Final annotations, OMS-Pose links, and dark-frame brightness."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

from oms_lab.match import match_boxes
from oms_lab.normalize import read_jsonl
from oms_lab.pose_score import score_pose
from oms_lab.qc import pose_scope

OMS_ATTR_KEYS = ("label", "seat", "age", "belt", "can_review", "occluded")


def _group_by_image(rows: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[row["image_uid"]].append(row)
    return grouped


def compare_oms_passes(
    pass_a: list[dict],
    pass_b: list[dict],
    images_by_uid: dict[str, dict],
    *,
    min_iou: float = 0.5,
) -> dict:
    """Compare two normalized OMS box lists on their shared image_uids."""
    by_a = _group_by_image(pass_a)
    by_b = _group_by_image(pass_b)
    shared_uids = sorted(set(by_a) & set(by_b))
    per_image = []
    ious: list[float] = []
    attr_diff_count = 0

    for uid in shared_uids:
        res = match_boxes(by_a[uid], by_b[uid], min_iou=min_iou)
        match_rows = []
        for pair in res["matches"]:
            a, b = pair["gold"], pair["pred"]
            diffs = [k for k in OMS_ATTR_KEYS if a.get(k) != b.get(k)]
            if diffs:
                attr_diff_count += 1
            ious.append(float(pair["iou"]))
            match_rows.append({
                "label": a["label"],
                "seat": a.get("seat"),
                "iou": round(float(pair["iou"]), 4),
                "attr_diffs": diffs,
                "uid_a": a["annotation_uid"],
                "uid_b": b["annotation_uid"],
            })
        per_image.append({
            "image_uid": uid,
            "file_name": images_by_uid.get(uid, {}).get("file_name", uid),
            "matched": len(res["matches"]),
            "only_a": len(res["unmatched_gold"]),
            "only_b": len(res["unmatched_pred"]),
            "matches": match_rows,
        })

    return {
        "n_shared_images": len(shared_uids),
        "n_matched": len(ious),
        "n_only_a": sum(row["only_a"] for row in per_image),
        "n_only_b": sum(row["only_b"] for row in per_image),
        "n_attr_diff_boxes": attr_diff_count,
        "mean_iou": None if not ious else round(sum(ious) / len(ious), 4),
        "min_iou": None if not ious else round(min(ious), 4),
        "per_image": per_image,
    }


def compare_pose_passes(
    pass_a: list[dict],
    pass_b: list[dict],
    images_by_uid: dict[str, dict],
    thresholds: dict,
) -> dict:
    """Compare two normalized Pose 17 lists matched by (image_uid, seat)."""
    map_a = {(row["image_uid"], row.get("seat")): row for row in pass_a}
    map_b = {(row["image_uid"], row.get("seat")): row for row in pass_b}
    shared_uids = sorted({uid for uid, _ in map_a} & {uid for uid, _ in map_b})
    results = []
    missing_in_b = []

    for key in sorted(map_a):
        uid, seat = key
        if uid not in shared_uids:
            continue
        if key not in map_b:
            missing_in_b.append({"image_uid": uid, "seat": seat})
            continue
        sc = score_pose(map_a[key]["points"], map_b[key]["points"], thresholds)
        results.append({
            "image_uid": uid,
            "file_name": images_by_uid.get(uid, {}).get("file_name", uid),
            "seat": seat,
            "scope_a": pose_scope(map_a[key]["points"]),
            "scope_b": pose_scope(map_b[key]["points"]),
            "state_accuracy": None if sc["state_accuracy"] is None else round(sc["state_accuracy"], 4),
            "visible_pck": None if sc["visible_pck"] is None else round(sc["visible_pck"], 4),
            "occluded_pck": None if sc["occluded_pck"] is None else round(sc["occluded_pck"], 4),
        })

    return {
        "n_compared": len(results),
        "missing_in_b": missing_in_b,
        "skeletons": results,
    }


def verify_oms_pose_links(boxes: list[dict], poses: list[dict], manifest_rows: list[dict]) -> dict:
    """Verify 1-to-1 seat consistency between final OMS person boxes and Pose skeletons."""
    pose_required_uids = {row["image_uid"] for row in manifest_rows if row.get("pose_required") is True}
    file_by_uid = {row["image_uid"]: row["file_name"] for row in manifest_rows}
    person_seats = {
        (row["image_uid"], row.get("seat"))
        for row in boxes
        if row.get("label") == "person"
    }
    pose_seats = {(row["image_uid"], row.get("seat")) for row in poses}

    orphan_poses = [
        {"image_uid": uid, "file_name": file_by_uid.get(uid, uid), "seat": seat}
        for uid, seat in sorted(pose_seats - person_seats)
    ]
    missing_poses = [
        {"image_uid": uid, "file_name": file_by_uid.get(uid, uid), "seat": seat}
        for uid, seat in sorted({k for k in person_seats if k[0] in pose_required_uids} - pose_seats)
    ]
    scopes = [
        {
            "image_uid": row["image_uid"],
            "file_name": file_by_uid.get(row["image_uid"], row["image_uid"]),
            "seat": row.get("seat"),
            "scope": pose_scope(row["points"]),
        }
        for row in poses
    ]
    return {
        "n_pose_required_persons": sum(1 for uid, _ in person_seats if uid in pose_required_uids),
        "n_poses": len(poses),
        "orphan_poses": orphan_poses,
        "missing_poses": missing_poses,
        "scopes": scopes,
        "all_linked": not orphan_poses and not missing_poses,
    }


def audit_image_brightness(
    images_dir: Path,
    file_names: list[str],
    *,
    low_lum_threshold: float = 0.10,
) -> dict:
    """Flag dark cabin images whose mean luminance falls below low_lum_threshold."""
    entries = []
    for name in sorted(file_names):
        path = images_dir / name
        if not path.is_file():
            continue
        with Image.open(path) as img:
            arr = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
        lum = float(arr.mean())
        entries.append({
            "file_name": name,
            "mean_luminance": round(lum, 4),
            "needs_gamma_boost": lum < low_lum_threshold,
        })
    return {
        "threshold": low_lum_threshold,
        "n_images": len(entries),
        "flagged_dark": [e["file_name"] for e in entries if e["needs_gamma_boost"]],
        "images": entries,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Cross-check OMS/Pose passes, links, and brightness.")
    parser.add_argument("--before", required=True, help="Normalized Pass 1 directory")
    parser.add_argument("--after", required=True, help="Normalized Final directory")
    parser.add_argument("--pass2", default="", help="Optional normalized Pass 2 directory")
    parser.add_argument("--manifest", default="qc/pack_manifest.jsonl", help="Work pack manifest")
    parser.add_argument("--thresholds", default="config/thresholds.yaml", help="Thresholds YAML")
    parser.add_argument("--images-dir", default="", help="Optional JPEG folder for brightness audit")
    parser.add_argument("--out", default="", help="Optional output JSON path")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    before_dir = Path(args.before)
    after_dir = Path(args.after)
    thresholds = yaml.safe_load(Path(args.thresholds).read_text(encoding="utf-8"))
    manifest_rows = read_jsonl(Path(args.manifest))
    images_by_uid = {row["image_uid"]: row for row in read_jsonl(after_dir / "images.jsonl")}

    after_boxes = read_jsonl(after_dir / "boxes.jsonl")
    after_poses = read_jsonl(after_dir / "poses.jsonl")
    before_boxes = read_jsonl(before_dir / "boxes.jsonl")
    before_poses = read_jsonl(before_dir / "poses.jsonl")

    report = {
        "before_vs_after_oms": compare_oms_passes(before_boxes, after_boxes, images_by_uid),
        "before_vs_after_pose": compare_pose_passes(before_poses, after_poses, images_by_uid, thresholds),
        "oms_pose_links": verify_oms_pose_links(after_boxes, after_poses, manifest_rows),
    }
    if args.pass2:
        pass2_dir = Path(args.pass2)
        p2_boxes = read_jsonl(pass2_dir / "boxes.jsonl")
        p2_poses = read_jsonl(pass2_dir / "poses.jsonl")
        report["pass1_vs_pass2_oms"] = compare_oms_passes(before_boxes, p2_boxes, images_by_uid)
        report["pass1_vs_pass2_pose"] = compare_pose_passes(before_poses, p2_poses, images_by_uid, thresholds)
    if args.images_dir:
        names = [row["file_name"] for row in manifest_rows]
        report["brightness_audit"] = audit_image_brightness(Path(args.images_dir), names)

    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
    print(json.dumps({
        "all_linked": report["oms_pose_links"]["all_linked"],
        "n_pose_required_persons": report["oms_pose_links"]["n_pose_required_persons"],
        "n_poses": report["oms_pose_links"]["n_poses"],
        "pass1_vs_pass2_oms_matched": report.get("pass1_vs_pass2_oms", {}).get("n_matched"),
        "flagged_dark": report.get("brightness_audit", {}).get("flagged_dark"),
    }, ensure_ascii=False))
    return 0 if report["oms_pose_links"]["all_linked"] else 4


if __name__ == "__main__":
    raise SystemExit(main())
