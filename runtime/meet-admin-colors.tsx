import type { CSSProperties } from "react";

const defaultColors = {
  sidebar: "#143226",
  background: "#f8f7f3",
  primary: "#21543c",
  table_header: "#e9eee7",
};

const sections = [
  ["overview", "Lớp học & môn học"],
  ["admin", "Học vụ"],
  ["attendance", "Điểm danh & video"],
  ["accounts", "Tài khoản và phân quyền"],
  ["configuration", "Cài đặt"],
  ["settings", "Tài khoản"],
  ["notices", "Thông báo"],
  ["help", "Trợ giúp"],
  ["audit", "Nhật ký"],
] as const;

type ColorPart = keyof typeof defaultColors;
type AdminColors = Partial<Record<ColorPart, string>> & { sections?: Record<string, string> };

const parts: [ColorPart, string][] = [
  ["sidebar", "Nền menu"],
  ["background", "Nền trang"],
  ["primary", "Màu nút chính"],
  ["table_header", "Tiêu đề bảng"],
];

function colorValue(value: unknown, fallback: string) {
  return typeof value === "string" && /^#[\da-f]{6}$/i.test(value) ? value : fallback;
}

function foreground(hex: string) {
  const channels = [1, 3, 5].map(start => parseInt(hex.slice(start, start + 2), 16) / 255);
  const [red, green, blue] = channels.map(value => value <= 0.04045
    ? value / 12.92
    : ((value + 0.055) / 1.055) ** 2.4);
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue > 0.179 ? "#000" : "#fff";
}

export function meetSchoolAdminStyle(colors: AdminColors | undefined, section: string) {
  const sidebar = colorValue(colors?.sidebar, defaultColors.sidebar);
  const background = colorValue(colors?.background, defaultColors.background);
  const primary = colorValue(colors?.primary, defaultColors.primary);
  const tableHeader = colorValue(colors?.table_header, defaultColors.table_header);
  const accent = colorValue(colors?.sections?.[section], primary);
  return {
    "--admin-sidebar": sidebar,
    "--admin-sidebar-text": foreground(sidebar),
    "--admin-canvas": background,
    "--admin-canvas-text": background === defaultColors.background ? "#142b22" : foreground(background),
    "--admin-accent": accent,
    "--admin-accent-text": foreground(accent),
    "--admin-table-header": tableHeader,
    "--admin-table-text": foreground(tableHeader),
  } as CSSProperties;
}

export function MeetAdminColorsEditor({ colors, onChange }: {
  colors?: AdminColors;
  onChange: (value: AdminColors | null) => void;
}) {
  const overrides = colors?.sections ?? {};
  const primary = colorValue(colors?.primary, defaultColors.primary);
  return <>
    <fieldset className="school-admin-color-group">
      <legend>Màu dùng chung</legend>
      <div className="school-admin-color-grid">
        {parts.map(([key, label]) => <label key={key} className="school-admin-color">
          <span>{label}</span>
          <input type="color" value={colorValue(colors?.[key], defaultColors[key])}
            onChange={event => onChange({ ...colors, [key]: event.currentTarget.value })} />
        </label>)}
      </div>
    </fieldset>
    <fieldset className="school-admin-color-group">
      <legend>Màu nhấn theo mục</legend>
      <div className="school-admin-color-grid">
        {sections.map(([key, label]) => <div className="school-admin-color-row" key={key}>
          <label className="school-admin-color">
            <span>{label}</span>
            <input type="color" value={colorValue(overrides[key], primary)}
              onChange={event => onChange({ ...colors, sections: { ...overrides, [key]: event.currentTarget.value } })} />
          </label>
          <button type="button" className="secondary" aria-label={`Dùng màu chung cho ${label}`}
            disabled={!overrides[key]} onClick={() => {
              const next = { ...overrides };
              delete next[key];
              onChange({ ...colors, sections: next });
            }}>Dùng màu chung</button>
        </div>)}
      </div>
    </fieldset>
    <button type="button" className="secondary" onClick={() => onChange(null)}>Khôi phục màu mặc định</button>
  </>;
}
