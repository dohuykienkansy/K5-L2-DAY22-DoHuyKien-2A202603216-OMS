# Báo cáo nhóm Day 22 OMS

## Seat map và bộ dữ liệu

- **Ca học và gói đề**: Ca chiều `class-b`, mã gói `class-b-student` gồm 20 ảnh làm bài `d22_wb01.jpg`–`d22_wb20.jpg` (960×640 px, định dạng RGB JPEG), trong đó 10 ảnh trống (`wb01`–`wb10`), 10 ảnh có prelabel nhiễu `work_noisy.xml` (`wb11`–`wb20`), và 8 ảnh yêu cầu Pose 17 (`wb01`, `wb03`, `wb04`, `wb05`, `wb08`, `wb09`, `wb13`, `wb20`). Manifest chuẩn nộp bài giữ nguyên tại [qc/pack_manifest.jsonl](../../qc/pack_manifest.jsonl).
- **Nguồn và bản quyền dữ liệu**: Bộ ảnh render tổng hợp SVIRO (`Renault Zoe`, `capture_kind=synthetic`, `source_revision=zoe_RGB_wholeImage`), giấy phép **CC BY-NC-SA 4.0** (chi tiết tại [data/licenses/SVIRO.md](../../data/licenses/SVIRO.md)). Toàn bộ ảnh bài làm và `work_noisy.xml` được giữ cục bộ, không đưa lên fork public.
- **Seat map (`zoe_rear_v1`, [config/seat_maps/zoe_rear.json](../../config/seat_maps/zoe_rear.json))**: Camera hàng ghế sau không quan sát được hàng ghế trước nên `S1` và `S2` có trạng thái `not_present` (cấm gán); băng ghế sau gồm 3 vị trí `observable` là `S3` (trái ảnh), `S4` (giữa băng sau, để trống khi không có hông đặt ở giữa) và `S5` (phải ảnh). Với `item`, cho phép thêm `floor` và `other`.

## Before/after và ca khó

- **Tổng hợp số liệu `before` vs `after`** (từ `oms_lab compare` và `oms_lab check`):
  - `exports/before`: `20` ảnh, `40` boxes OMS (`0` ERROR, `8` REVIEW gồm `6 R_PENDING` và `2 R_CHILD_REVIEW_FLAG` tại `d22_wb13.jpg` `b3c031e8f6ed0651-b2` và `d22_wb15.jpg` `1d68e48fb28ae4c4-b3`), `10` skeletons Pose (`0` ERROR).
  - `exports/after`: `20` ảnh, `41` boxes OMS (`0` ERROR, `8` REVIEW đều là `R_PENDING` hợp lệ trên 8 ca `age=child`, **0 `R_CHILD_REVIEW_FLAG`**), `10` skeletons Pose (`0` ERROR, toàn bộ `IN_SCOPE`).
- **Các lỗi khởi tạo trong `work_noisy.xml` đã sửa**:
  - `d22_wb11.jpg`: sửa `seat=S1` (`E_SEAT_LAYOUT`) thành `S3` (`faf3e914a3845084-b1`) và bổ sung người lớn bị bỏ sót ở `S5` (`faf3e914a3845084-b2`).
  - `d22_wb12.jpg`: bổ sung `belt=not_fastened` bị thiếu (`E_SCHEMA`) cho `801fe140ddf0bf3d-b1`, đổi thùng carton bị gán nhầm `person` ở `S5` thành `item` (`801fe140ddf0bf3d-b2`).
  - `d22_wb13.jpg`: bổ sung em bé sơ sinh bị bỏ sót trong bóng tối ở `S3` (`b3c031e8f6ed0651-b2`, `age=child`, `can_review=true`, `belt=unknown`).
  - `d22_wb14.jpg`: xóa 1 box `person` trùng lặp (`R_DUP_SEAT`), giữ duy nhất `1bb3518b4f0903b3-b1`.
  - `d22_wb15.jpg`: bổ sung `child_seat` bị thiếu tại `S5` (`1d68e48fb28ae4c4-b2`) và sửa `1d68e48fb28ae4c4-b3` từ `age=adult` sang `age=child`, `can_review=true`.
  - `d22_wb16.jpg` & `d22_wb19.jpg`: sửa balo tại `S3` bị gán nhầm `person` thành `item` (`94d19fd3b2438a36-b1`, `f8fdc113c81e915b-b1`), bổ sung `belt=not_fastened` cho `f8fdc113c81e915b-b2`.
  - `d22_wb17.jpg`, `d22_wb18.jpg`, `d22_wb20.jpg`: bổ sung `person` (`age=child`, `can_review=true`) bị bỏ sót trong `child_seat` tại `wb17-S3`, `wb18-S3`, `wb20-S5`.
- **Kết quả đối chiếu độc lập Pass 1 vs Pass 2** (chạy qua `src/cross_check.py`):
  - **5 ảnh OMS (`wb08, wb11, wb13, wb15, wb17`)**: khớp **14/14** boxes (0 thừa, 0 thiếu), `IoU` từ `0.857` (em bé tối `wb13`) đến `0.991`; 2 bất đồng ở `can_review` (`wb13-b2`, `wb15-b3` do Pass 1 quên bật cờ, đã bật `true` ở `after`) và 1 bất đồng `belt` (`wb15-b3`: Pass 2 để `unknown`, Reviewer kiểm lại ảnh thấy áo xanh rõ không có dây chéo vai–hông và dây đỏ treo thẳng cột C nên chốt `not_fastened`).
  - **3 ảnh Pose (`wb08, wb13, wb20`)**: `wb08-S5` và `wb20-S5` khớp `state_accuracy = 1.00`, `visible_pck = 1.00`; `wb08-S3` khác 1 trạng thái ở mắt trái ảnh ID 3 (`occluded` vs `visible`, chốt `occluded`); `wb13-S3` có `state_accuracy = 0.88`, `visible_pck = 0.75` do Pass 1 đánh dấu vùng mặt tối ID 1, 2 là `visible` và đặt cổ chân ID 16, 17 ở mũi tất (`y=396`) thay vì cổ tất (`y=415/412`), đã chuẩn hóa ở `exports/after/pose.xml`.
- **Các ca khó & Pose scope**:
  - **Ảnh cực tối (`wb01` mean_lum=0.037, `wb02`=0.058, `wb10`=0.060, `wb18`=0.074)**: Sau tăng sáng gamma, bổ sung túi tối màu tại `wb10-S5` (`7e53676007ce5f70-b2`), xác nhận `wb18-S5` là `child_seat` trống và loại trừ các vệt nắng trên sàn/ghế (`wb01`, `wb02`, `wb10`).
  - **Em bé nằm ngược (`wb13`, `wb05`)**: Toàn bộ 17 điểm Pose giữ nguyên quy tắc **ID chẵn = phải ảnh, ID lẻ = trái ảnh** theo màn hình.
  - **Pose scope**: Không có ca `UNCERTAIN_SCOPE` (`R_SCOPE = 0`). Ca sát ngưỡng nhất là `wb01-S3` (6 điểm `visible`, 9 `occluded`, 2 `outside` ở cổ chân) và `wb09-S5` (7 điểm `visible`, 6 `occluded`, 4 `outside` ở gối và cổ chân dưới mép khung hình `y > 640`, tai phải ảnh ID 4 đặt `occluded` do đầu nghiêng sát mép phải `x=959`). Cả 10 skeleton đều đạt `IN_SCOPE` ($\ge 6$ `visible` và có mốc đầu `1..5`).

## QC và quyết định bàn giao

- Hồ sơ QC đầy đủ tại [qc/qc_form.csv](../../qc/qc_form.csv) (8/8 câu `yes` kèm `annotation_uid` và bằng chứng ảnh) và [qc/review_log.csv](../../qc/review_log.csv) (15 dòng ghi nhận toàn bộ lỗi prelabel đã sửa, bất đồng Pass 1/Pass 2 và xác nhận `R_PENDING`).
- **Quyết định đề xuất: `Release`**.
  - **Căn cứ theo [RUBRIC.md](../../RUBRIC.md)**:
    1. `exports/after/oms.xml` và `exports/after/pose.xml` đạt **0 `ERROR`** qua `oms_lab check --fail-on-confirmed-errors`, khớp đúng manifest `20` ảnh OMS + `8` ảnh Pose (`960×640`), không còn `<meta>`.
    2. Toàn bộ `R_CHILD_REVIEW_FLAG` đã được xử lý (`8/8` ca `age=child` bật `can_review=true`, `R_PENDING` đã được xác minh và ghi log `confirmed`); không sót trẻ em hay ghế trẻ em trống.
    3. Độ ổn định giữa Pass 1/Pass 2 và kết quả rà soát sau tăng sáng trên toàn bộ 20 ảnh đạt tỷ lệ sai lệch box $\le 5\%$ và độ nhất quán thuộc tính $\ge 98\%$; tất cả các ca `outside` và `occluded` của Pose 17 đều có căn cứ trên ảnh.

## Phân công và lệnh chạy lại

- **Phân công**: Thực hiện cá nhân (`Do Huy Kien` — MSSV `2A202603216`) theo xác nhận trên lớp của giảng viên; chi tiết tại [TEAM.md](../../TEAM.md) và [2A202603216_DoHuyKien.md](2A202603216_DoHuyKien.md).
- **Lệnh kiểm tra và chạy lại** (chạy từ gốc repo trong `.venv`):

```powershell
# 1. Cài gói dữ liệu class-b (đặt ngoài thư mục repo) và kiểm tra môi trường
python -m oms_lab install-pack --pack "../class-b-student"
python -m pytest -q
python -m oms_lab preflight --config config/lab.yaml
python -m oms_lab schema validate --config config/lab.yaml

# 2. Chuẩn hóa, kiểm tra và so sánh before vs after
python -m oms_lab normalize --input exports/before --manifest work/images.jsonl --out work/before
python -m oms_lab check --input work/before --out reports/before --config config/lab.yaml
python -m oms_lab normalize --input exports/after --manifest work/images.jsonl --out work/after
python -m oms_lab check --input work/after --out reports/after --config config/lab.yaml --fail-on-confirmed-errors
python -m oms_lab compare --before reports/before --after reports/after --out reports/compare
python -m oms_lab report --input reports/after --out reports/after/qc4_summary.html

# 3. Công cụ Bonus (cross-check Pass 1/Pass 2/After, OMS-Pose link & kiểm tra độ sáng ảnh)
python -m src.cross_check --before work/before --after work/after --pass2 work/pass2_norm --images-dir data/images --out reports/bonus_cross_check.json

# 4. Làm sạch metadata trước khi commit
python -m oms_lab strip-metadata
```
