// Mọi câu chữ hiển thị cố định của trang. Câu bắt buộc giữ nguyên văn (test/text.test.ts kiểm).

export const PRODUCT = 'dự báo tức thời mưa (theo ước lượng vệ tinh IMERG)';
export const TITLE = 'Mưa Hà Nội — replay mùa mưa 2025';

export const ICON_NOTE =
  'chỉ báo dựa trên mưa tích lũy, không phải dự báo ngập. Không có icon ≠ không ngập';
export const ICON_GC_NOTE =
  'icon GC (vận hành) có thể trễ hoặc báo thừa so với icon IMERG (hậu kiểm)';
export const NEWS_NOTE = 'Tin lịch sử từ báo chí, không phải dự báo ngập';
export const PROB_NOTE =
  'Xác suất là xác suất mưa vượt ngưỡng cường độ (mm/h) của mô hình nowcast, không phải xác suất ngập lụt.';
export const HEAVY_LABEL = '≥ 7,6 mm/h (thử nghiệm)';
export const LIGHT_LABEL = '≥ 2,5 mm/h';
export const HEAVY_NOTE = 'Lớp 7,6 mm/h là thử nghiệm, không dùng để cảnh báo.';
export const CIRCLE_NOTE =
  'Giá trị trong vòng tròn: trung bình theo diện tích phần ô 0,1° nằm trong vòng tròn, và ô cao nhất kèm hướng.';

// Ghi chú bắt buộc theo manifest / docs/metadata/datasets/replay.yaml (known_limits).
export const BANNER_NOTES: { id: string; text: string }[] = [
  {
    id: 'a1',
    text:
      'A1 — ngày 01/05/2025: 07:00–12:30 (giờ VN) icon không có dữ liệu (thiếu mưa 6 h và 24 h); 13:00–06:30 hôm sau icon chỉ tính từ mưa 6 h (mưa 24 h có từ 02/05 07:00).',
  },
  {
    id: 'p4h_outage',
    text:
      'Mô hình ứng viên p4h trống 12–31/10/2025 (giờ UTC) do sự cố vệ tinh Himawari-9; v1 vẫn có.',
  },
  {
    id: 'october',
    text:
      'Tháng 10/2025: mô hình ứng viên dùng bản huấn luyện cuối (final fit) và nhãn IMERG Late — tách khỏi phần đánh giá chéo.',
  },
  {
    id: 'missing_frames',
    text: '30/9 và 31/10/2025: +30 phút / +60 phút thiếu vài mốc (không có hàng nguồn).',
  },
];

export const LIMITS: string[] = [
  'v1 là mô hình chính thức nhưng chỉ có 47 ô 0,1° của thành phố; các ô vành để trống.',
  'p4h là mô hình ứng viên (chỉ demo), không thay thế v1.',
  'Mưa quan trắc và nhãn là IMERG (ước lượng vệ tinh), không phải trạm đo mưa.',
  'Lớp 7,6 mm/h là thử nghiệm.',
  'v1 không hoàn toàn độc lập với năm 2025 (tập test đã được đọc một lần); Yagi 2024 dùng dự báo ngoài-fold của năm 2024.',
  'Lưới 0,1° (≈ 11 km): không thể hiện chi tiết từng phố.',
  'Đây là replay dữ liệu quá khứ (01/05–31/10/2025), không phải dữ liệu thời gian thực.',
];

export const REASON_TEXT: Record<string, string> = {
  '': '',
  himawari_outage: 'trống do sự cố vệ tinh Himawari-9',
  v1_city_only: 'v1 chỉ tính cho 47 ô thành phố',
  no_source_row: 'thiếu hàng nguồn ở mốc này',
  no_source: 'không có nguồn',
  no_data: 'không có dữ liệu',
};

export const ICON_TEXT: Record<string, string> = {
  none: 'không có',
  possible: 'có thể',
  high: 'cao',
  no_data: 'không có dữ liệu',
};

export const EVENT_LABELS: Record<string, string> = {
  yagi: 'Bão Yagi 6–8/9/2024',
  wet0930: 'Mưa lớn 30/9/2025',
  wettest3: 'Ngày mưa nhiều nhất',
  matmo: 'Hoàn lưu bão Matmo 6–7/10/2025',
};

export const EVENT_TYPE_TEXT: Record<string, string> = {
  rainfall_observation: 'Lượng mưa',
  flood_observation: 'Ghi nhận ngập',
  flood_impact: 'Ảnh hưởng',
  context: 'Bối cảnh',
};

export const FRAME_LABELS = ['Đang diễn ra', '+30 phút', '+60 phút'] as const;
export const AREA_FRAME_LABELS = ['Nay', '+30', '+60'] as const;

export const BASEMAP_ATTRIBUTION =
  'Bản đồ nền: <a href="https://openfreemap.org" target="_blank" rel="noopener">OpenFreeMap</a> © <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors</a> (ODbL)';

// Lớp "Điểm có nguy cơ úng ngập" (ngưỡng tạm thời, public/data/flood_points_rules.json).
export const FP_LAYER_LABEL = 'Điểm có nguy cơ úng ngập';
export const FP_NOTE = 'Cảnh báo tại các điểm ngập đã biết, ngưỡng tạm thời; không có icon ≠ không ngập.';
export const FP_NEXT_LABEL = 'Đến mốc có cảnh báo tiếp theo';
export const FP_ATTRIBUTION =
  'Danh sách điểm ngập: Sở Xây dựng / Công ty Thoát nước Hà Nội (qua báo chí), TT Dự báo KTTV quốc gia, báo chí; toạ độ © OpenStreetMap contributors (Nominatim, ODbL)';
export const FP_KIND_TEXT: Record<string, string> = {
  point: 'điểm / nút giao',
  segment: 'đoạn đường',
  underpass: 'hầm chui',
  area: 'khu vực',
};
export const FP_UNVERIFIED = 'Nguồn tổng hợp, chưa kiểm từng văn bản';
export const FP_HELD = 'đang giữ — mưa đã giảm';
export const FP_GEOM_NOTE: Record<string, string> = {
  approx_street: 'Vị trí gần đúng: một điểm trên tuyến phố, không phải đúng đoạn ngập.',
  approx_area: 'Vị trí gần đúng của khu vực.',
};

// Ô tìm kiếm
export const SEARCH_LABEL = 'Tìm phường/xã, đường/phố hoặc điểm ngập';
export const SEARCH_PLACEHOLDER = 'Tìm phường/xã, đường, điểm ngập (gõ không dấu được)';
export const SEARCH_NONE = 'Không tìm thấy phường/xã, đường/phố hay điểm ngập nào';
export const SEARCH_LOADING = 'Đang tải danh mục đường/phố…';
