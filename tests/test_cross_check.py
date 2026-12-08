import json
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

from src.cross_check import (
    audit_image_brightness,
    compare_oms_passes,
    compare_pose_passes,
    main,
    verify_oms_pose_links,
)

ROOT = Path(__file__).resolve().parents[1]
THR = yaml.safe_load((ROOT / "config/thresholds.yaml").read_text(encoding="utf-8"))


def _box(uid, ann_uid, label, bbox, seat="S3", **extra):
    row = {
        "image_uid": uid,
        "annotation_uid": ann_uid,
        "label": label,
        "bbox": bbox,
        "seat": seat,
        "occluded": False,
    }
    row.update(extra)
    return row


def _pose(uid, ann_uid, seat="S3", offset=0.0):
    pts = [{"id": i, "state": "visible", "x": 100.0 + i * 2 + offset, "y": 200.0 + i} for i in range(1, 18)]
    return {"image_uid": uid, "annotation_uid": ann_uid, "label": "person", "seat": seat, "points": pts}


def test_compare_oms_passes_detects_attr_diffs_and_unmatched():
    imgs = {"u1": {"image_uid": "u1", "file_name": "img1.jpg"}}
    a = [_box("u1", "a1", "person", [10, 10, 100, 200], age="child", belt="unknown", can_review=False)]
    b = [
        _box("u1", "b1", "person", [12, 10, 100, 200], age="child", belt="unknown", can_review=True),
        _box("u1", "b2", "item", [300, 300, 400, 400], seat="S5"),
    ]
    res = compare_oms_passes(a, b, imgs)
    assert res["n_matched"] == 1
    assert res["n_only_b"] == 1
    assert res["n_attr_diff_boxes"] == 1
    assert res["per_image"][0]["matches"][0]["attr_diffs"] == ["can_review"]


def test_compare_pose_and_verify_links():
    imgs = {"u1": {"image_uid": "u1", "file_name": "img1.jpg"}}
    manifest = [{"image_uid": "u1", "file_name": "img1.jpg", "pose_required": True}]
    p1 = [_pose("u1", "p1", seat="S3", offset=0.0)]
    p2 = [_pose("u1", "p2", seat="S3", offset=2.0)]
    pose_cmp = compare_pose_passes(p1, p2, imgs, THR)
    assert pose_cmp["n_compared"] == 1
    assert pose_cmp["skeletons"][0]["visible_pck"] == 1.0

    boxes = [_box("u1", "b1", "person", [10, 10, 100, 200], seat="S3")]
    ok = verify_oms_pose_links(boxes, p1, manifest)
    assert ok["all_linked"] is True

    bad = verify_oms_pose_links(boxes, [_pose("u1", "p1", seat="S5")], manifest)
    assert bad["all_linked"] is False
    assert len(bad["orphan_poses"]) == 1
    assert len(bad["missing_poses"]) == 1


def test_audit_brightness_flags_dark_images(tmp_path):
    dark = np.full((32, 32, 3), 10, dtype=np.uint8)
    bright = np.full((32, 32, 3), 180, dtype=np.uint8)
    Image.fromarray(dark).save(tmp_path / "dark.jpg")
    Image.fromarray(bright).save(tmp_path / "bright.jpg")
    res = audit_image_brightness(tmp_path, ["dark.jpg", "bright.jpg"], low_lum_threshold=0.10)
    assert res["flagged_dark"] == ["dark.jpg"]


def test_cli_end_to_end_on_synthetic_dirs(tmp_path):
    for sub in ("before", "after", "pass2"):
        (tmp_path / sub).mkdir()
    manifest_rows = [{"image_uid": "u1", "file_name": "a.jpg", "pose_required": True}]
    (tmp_path / "manifest.jsonl").write_text(json.dumps(manifest_rows[0]) + "\n", encoding="utf-8")
    img_row = json.dumps({"image_uid": "u1", "file_name": "a.jpg", "width": 960, "height": 640}) + "\n"
    box_row = json.dumps(_box("u1", "b1", "person", [10, 10, 100, 200], seat="S3")) + "\n"
    pose_row = json.dumps(_pose("u1", "p1", seat="S3")) + "\n"
    for sub in ("before", "after", "pass2"):
        (tmp_path / sub / "images.jsonl").write_text(img_row, encoding="utf-8")
        (tmp_path / sub / "boxes.jsonl").write_text(box_row, encoding="utf-8")
        (tmp_path / sub / "poses.jsonl").write_text(pose_row, encoding="utf-8")
    out_file = tmp_path / "out.json"
    code = main([
        "--before", str(tmp_path / "before"),
        "--after", str(tmp_path / "after"),
        "--pass2", str(tmp_path / "pass2"),
        "--manifest", str(tmp_path / "manifest.jsonl"),
        "--thresholds", str(ROOT / "config/thresholds.yaml"),
        "--out", str(out_file),
    ])
    assert code == 0
    payload = json.loads(out_file.read_text(encoding="utf-8"))
    assert payload["oms_pose_links"]["all_linked"] is True
    assert payload["pass1_vs_pass2_oms"]["n_matched"] == 1
