#!/usr/bin/env python3
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parent.parent
api = Path(sys.argv[1])


def replace(name, old, new):
    path = api / name
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise SystemExit(f"Unexpected upstream source in {name}")
    path.write_text(text.replace(old, new), encoding="utf-8")


shutil.copyfile(root / "runtime/meet_central.go", api / "meet_central.go")
shutil.copyfile(root / "runtime/meet_native_recorders.go", api / "meet_native_recorders.go")
shutil.copyfile(root / "runtime/meet_central_test.go", api / "meet_central_test.go")
shutil.copyfile(root / "runtime/meet_setup.go", api / "meet_setup.go")
shutil.copyfile(root / "runtime/meet_media.go", api / "meet_media.go")
shutil.copyfile(root / "runtime/meet_recording_policy.go", api / "meet_recording_policy.go")
shutil.copyfile(root / "runtime/meet-setup.tsx", api / "../web/src/setup.tsx")
shutil.copyfile(root / "runtime/meet-school-theme.css", api / "../web/src/meet-school-theme.css")
shutil.copyfile(root / "runtime/meet_admin_colors.go", api / "meet_admin_colors.go")
shutil.copyfile(root / "runtime/meet-admin-colors.tsx", api / "../web/src/school-admin-colors.tsx")
shutil.copyfile(root / "runtime/meet-school-admin.css", api / "../web/src/meet-school-admin.css")
replace("../web/src/main.tsx", 'import "./academy-class-space.css";\n',
        'import "./academy-class-space.css";\nimport "./meet-school-theme.css";\n')
replace("../web/src/main.tsx", '''              {!managed && (
                <section className="section">
                  <h2>Cấu hình hệ thống dùng chung</h2>
                  <p>
                    SFU theo lớp, TURN, R2, thời hạn ghi hình và lịch sao lưu.
                    Cần mã cài đặt riêng của người vận hành VPS.
                  </p>
                  <a href="/setup" target="_blank" rel="noreferrer">
                    Mở cấu hình SFU / R2 / sao lưu ↗
                  </a>
                </section>
              )}
''', "")
replace("../web/src/main.tsx", '  const [managed, setManaged] = useState(false);\n', "")
replace("../web/src/main.tsx", '          setManaged(v.managed);\n', "")
replace("../web/src/main.tsx", '          {page === "settings" && <AccountAppearance/>}\n', "")
replace("../web/src/main.tsx",
        'import {AccountAppearance,SchoolNavIcon,useSchoolAppearance,useSchoolAppearanceIdentity} from "./school-appearance";',
        'import {SchoolNavIcon,useSchoolAppearance} from "./school-appearance";')
replace("../web/src/main.tsx", ' useSchoolAppearanceIdentity();\n', "")
overview_lines = (
    '          {page==="overview"&&user.role==="admin"&&<SchoolThemeOverview courses={courses} meetings={meetings} classes={user.role==="admin"?classes:[]} role={user.role}/>}\n',
    '          {page==="overview"&&!(schoolPathQuery(location.pathname,location.search).get("mon-hoc"))&&<SchoolToday role={user.role} demo={demo} meetings={meetings} onOpen={openRoom} canTeach={allowed("meetings")}/>}\n',
)
replace("../web/src/main.tsx", "".join(overview_lines), "".join(reversed(overview_lines)))
replace("../web/src/school-account-menu.tsx", "AppearanceCycle,SchoolNavIcon", "SchoolNavIcon")
replace("../web/src/school-account-menu.tsx", "<AppearanceCycle/>", "")
replace("../web/src/school-experience.tsx", "import {setSchoolDefault} from './school-appearance';\n", "")
replace("../web/src/school-experience.tsx", "setSchoolDefault(v.brand?.theme,v.brand?.role_themes===true);", "")
school_settings = api / "../web/src/school-settings.tsx"
settings_source = school_settings.read_text(encoding="utf-8")
start = settings_source.index("<AppearanceChoices")
end = settings_source.index('<div className="school-form-grid">', start)
school_settings.write_text((settings_source[:start] + settings_source[end:]).replace(
    "import {AppearanceChoices} from './school-appearance';\n", ""), encoding="utf-8")
appearance = api / "../web/src/school-appearance.tsx"
source = appearance.read_text(encoding="utf-8")
appearance.write_text('''export function useSchoolAppearance() { return {theme: "classroom" as const}; }

''' + source[source.index("export function SchoolNavIcon"):], encoding="utf-8")
(api / "../web/src/school-appearance.test.ts").write_text('''import {test, expect} from "vitest";
import {useSchoolAppearance} from "./school-appearance";
test("school accounts use the single classroom theme", () => {
  expect(useSchoolAppearance()).toEqual({theme: "classroom"});
});
''', encoding="utf-8")
replace("../web/src/school-today.tsx",
        "<h2>{role==='teacher'?'Lịch dạy':'Lịch học'}</h2>{dateControl}",
        "<div className=\"school-schedule-head\"><h2>{role==='teacher'?'Lịch dạy':'Lịch học'}</h2>{dateControl}</div>")
replace("../web/src/school-today.tsx",
        '      {dateControl}\n      <div className="section-title">',
        '      <div className="section-title school-schedule-head">')
replace("../web/src/school-today.tsx",
        '        {displayRole !== "student" && (issues.length > 0 || attention) && (',
        '        {dateControl}\n        {displayRole !== "student" && (issues.length > 0 || attention) && (')
replace("config.go", "func loadSettings() (systemSettings, error) {", "func loadLocalSettings() (systemSettings, error) {")
replace("allocation.go", "\t\tp, e = chooseProvider(eligible, last)",
        "\t\tif !meetSFURoundRobin() { last = \"\" }\n\t\tp, e = chooseProvider(eligible, last)")
replace("recording_policy.go", '\t"errors"\n', '\t"errors"\n\t"os"\n')
replace("recording_policy.go", "func defaultRecordingMode(ctx context.Context, db recordingPolicyReader, school string) (string, error) {",
        "func defaultRecordingMode(ctx context.Context, db recordingPolicyReader, school string) (string, error) {\n"
        "\tif mode := meetDefaultRecordingMode(); mode != \"\" { return mode, nil }")
replace("recording_policy.go", "if cfg, err := loadSettings(); err == nil && cfg.CloudRecording.ready() && cfg.R2.Enabled {",
        'if cfg, err := loadSettings(); os.Getenv("MEET_CENTRAL_URL") == "" && err == nil && cfg.CloudRecording.ready() && cfg.R2.Enabled {')
replace("recording_workers.go", '\traw, e := a.cache.GetDel(r.Context(), "recorder-enroll:"+digest(in.Code)).Result()',
        '\tif a.enrollNativeMeetRecorder(w, r, in.Code, in.Platform, in.Version) { return }\n'
        '\traw, e := a.cache.GetDel(r.Context(), "recorder-enroll:"+digest(in.Code)).Result()')
replace("recording_workers.go", '\tvar availability struct {\n\t\tAvailable *bool',
        '\tconfig, allowed := a.allowNativeMeetRecorder(r.Context(), node)\n'
        '\tif !allowed { problem(w, http.StatusUnauthorized, "Máy ghi không nhận lớp mới"); return }\n'
        '\tvar availability struct {\n\t\tAvailable *bool')
replace("recording_workers.go", "\tfor _, c := range list {\n\t\tkind := \"\"",
        "\tif len(list) > 0 {\n"
        "\t\trelease, allowed := a.takeNativeRecorderTurn(r.Context(), config, school, node)\n"
        "\t\tif !allowed { send(w, 200, map[string]any{\"job\": nil}); return }\n"
        "\t\tdefer release()\n\t}\n\tfor _, c := range list {\n\t\tkind := \"\"")
replace("recording_workers.go", "\t\tif j, ok := a.claimRecording(r, school, c.meeting, c.owner, node, kind); ok {\n",
        "\t\tif j, ok := a.claimRecording(r, school, c.meeting, c.owner, node, kind); ok {\n"
        "\t\t\ta.recordNativeRecorderTurn(r.Context(), config, school, node)\n")
replace("sfu_budget.go", '\t"errors"\n', '\t"errors"\n\t"io"\n')
replace("sfu_budget.go", "func managedSFUBudget(db *sql.DB) error {",
        "func managedSFUBudget(db *sql.DB) error {\n\treturn writeSFUBudget(db, os.Stdout)\n}\n\n"
        "func writeSFUBudget(db *sql.DB, output io.Writer) error {")
replace("sfu_budget.go", "json.NewEncoder(os.Stdout)", "json.NewEncoder(output)")
replace("config.go", "type sfuProvider struct {", 'type sfuProvider struct {\n\tMaxRooms int `json:"-"`')
replace("sfu_budget.go", "\t\tif !p.Enabled {\n\t\t\tcontinue\n\t\t}\n\t\tvar used uint64\n", """\t\tif !p.Enabled {
			continue
		}
		if p.MaxRooms > 0 {
			var active int
			if err := db.QueryRowContext(ctx, `SELECT COUNT(*) FROM meeting_sfu_bindings b
			 JOIN meetings m ON m.school_id=b.school_id AND m.id=b.meeting_id
			 WHERE b.app_id=? AND m.status IN ('live','scheduled')
			 AND NOT EXISTS (SELECT 1 FROM meeting_breakout_rooms rr WHERE rr.school_id=m.school_id AND rr.meeting_id=m.id)`, p.AppID).Scan(&active); err != nil {
				return nil, err
			}
			if active >= p.MaxRooms {
				out[i].Enabled = false
				continue
			}
		}
		var used uint64
""")
replace("cloudflare.go", '\t"net/url"\n', '\t"net/url"\n\t"os"\n')
replace("cloudflare.go", "\tres, e := a.client.Do(req)\n",
        "\tif e = meetCloudTarget(req); e != nil { return nil, e }\n"
        "\tclient := *a.client\n"
        "\tif os.Getenv(\"MEET_CENTRAL_URL\") != \"\" {\n"
        "\t\tclient.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }\n"
        "\t}\n"
        "\tres, e := client.Do(req)\n")
replace("setup.go", "func (a *app) setupUnlock(w http.ResponseWriter, r *http.Request) {\n",
        "func (a *app) setupUnlock(w http.ResponseWriter, r *http.Request) {\n"
        "\tif a.centralSetupClosed(r) { problem(w, 403, \"Khởi tạo đã kết thúc\"); return }\n")
replace("setup.go", "\t\tc, e := r.Cookie(\"meet_operator\")\n",
        "\t\tif a.centralSetupClosed(r) { problem(w, 403, \"Khởi tạo đã kết thúc\"); return }\n"
        "\t\tc, e := r.Cookie(\"meet_operator\")\n")
replace("setup.go", '\t_, tokenErr := os.Stat(configPath("setup-token"))\n',
        '\tif os.Getenv("MEET_CENTRAL_URL") != "" {\n'
        '\t\t_, err := centralConfig()\n'
        '\t\tsend(w, 200, map[string]bool{"initialized": n > 0, "available": n == 0 && err == nil})\n'
        '\t\treturn\n\t}\n\t_, tokenErr := os.Stat(configPath("setup-token"))\n')
replace("setup.go", "\tif !setupTokenMatches(in.Token) {\n",
        '\tvalid, err := a.meetSetupCode(r, in.Token)\n'
        '\tif err != nil { problem(w, 503, "Chưa xác minh được mã website với Meet API"); return }\n'
        '\tif !valid {\n')
replace("setup.go", '\t\tproblem(w, 403, "Mã cài đặt không đúng")\n',
        '\t\tif os.Getenv("MEET_CENTRAL_URL") != "" { problem(w, 403, "Mã website không hợp lệ hoặc đã hết hạn."); return }\n'
        '\t\tproblem(w, 403, "Mã cài đặt không đúng")\n')
replace("setup.go", 'func (a *app) setupGet(w http.ResponseWriter, r *http.Request) {\n',
        'func (a *app) setupGet(w http.ResponseWriter, r *http.Request) {\n'
        '\tif os.Getenv("MEET_CENTRAL_URL") != "" { send(w, 200, map[string]bool{"initialized": false}); return }\n')
replace("setup.go", '\tif configPath("settings.json") == "" {\n',
        '\tif os.Getenv("MEET_CENTRAL_URL") != "" { a.meetCreateFirstSchool(w, r, in.School); return }\n'
        '\tif configPath("settings.json") == "" {\n')
replace("main.go", '\tgo a.retentionLoop(ctx)\n',
        '\tgo a.retentionLoop(ctx)\n\tgo a.centralRecordingPolicyLoop(ctx)\n\tgo a.reportMeetSFUMetrics(ctx)\n\tgo a.reportNativeMeetRecorders(ctx)\n')
replace("main.go", "\tif e = migrateLessonRecording(c); e != nil {\n\t\treturn e\n\t}\n",
        "\tif e = migrateLessonRecording(c); e != nil {\n\t\treturn e\n\t}\n"
        "\tif e = migrateNativeMeetRecorders(c); e != nil { return e }\n")
replace("retention.go", '\tif !cfg.R2.Enabled {\n',
        '\tif !cfg.R2.Enabled || !a.centralRecordingPolicyCurrent(cfg) {\n')
replace("main.go", '\tm.HandleFunc("GET /api/meetings/{id}/recordings/{recording}/download", a.auth(a.recordingDownload))\n',
        '\tm.HandleFunc("GET /api/meetings/{id}/recordings/{recording}/download", a.auth(a.recordingDownload))\n'
        '\tif os.Getenv("MEET_CENTRAL_URL") != "" {\n'
        '\t\tm.HandleFunc("GET /api/media-object/{token}", a.auth(a.meetMediaTransfer))\n'
        '\t\tm.HandleFunc("PUT /api/media-object/{token}", a.auth(a.meetMediaTransfer))\n'
        '\t}\n')
replace("recording.go",
        '\tsend(w, 201, map[string]string{"id": id, "upload_url": signed.URL, "content_type": "video/webm"})',
        '\tlink, ok := a.meetMediaLink(w, r, signed.URL, http.MethodPut, 15*time.Minute, 1<<30)\n'
        '\tif ok { send(w, 201, map[string]string{"id": id, "upload_url": link, "content_type": "video/webm"}) }')
replace("recording.go", '\tsend(w, 200, map[string]string{"url": out.URL})',
        '\tlink, ok := a.meetMediaLink(w, r, out.URL, http.MethodGet, ttl, 0)\n'
        '\tif ok { send(w, 200, map[string]string{"url": link}) }')
replace("recording_multipart.go", '\tsend(w, 200, map[string]string{"url": out.URL})',
        '\tlink, ok := a.meetMediaLink(w, r, out.URL, http.MethodPut, 15*time.Minute, in.Size)\n'
        '\tif ok { send(w, 200, map[string]string{"url": link}) }')
for route in (
    'POST /api/setup/check-sfu", a.operator(a.setupCheckSFU',
    'GET /api/setup/updates", a.operator(a.updateStatus',
    'POST /api/setup/updates", a.operator(a.updateRequest',
):
    line = '\tm.HandleFunc("' + route + '))\n'
    replace("main.go", line, '\tif os.Getenv("MEET_CENTRAL_URL") == "" {\n' + line + '\t}\n')

translation_file = api / "../web/src/school-english.json"
translations = json.loads(translation_file.read_text(encoding="utf-8"))
translations.update({
    "Chưa kết nối được với máy chủ. Vui lòng thử lại.": "Could not connect to the server. Try again.",
    "Đang chờ kết nối để mở lớp Live.": "Waiting for a connection to open the live class.",
    "Đang kết nối lại để cập nhật phòng học.": "Reconnecting to update the classroom.",
    "Khởi tạo đã kết thúc": "Setup is complete.",
    "Chưa xác minh được mã website với Meet API": "Meet API could not verify the website code.",
    "Khởi tạo website": "Set up the website",
    "Website chưa kết nối Meet API.": "The website is not connected to Meet API.",
    "Lấy mã trong Meet API → Website → Chi tiết → Tạo mã website.": "Get a code in Meet API → Website → Details → Generate website code.",
    "Mã website": "Website code",
    "Mã website không hợp lệ hoặc đã hết hạn.": "The website code is invalid or has expired.",
    "Tạo trường và tài khoản quản trị": "Create the school and administrator account",
    "Meet API quản lý kết nối Live, ghi hình và sao lưu.": "Meet API manages live connections, recordings, and backups.",
    "Khởi tạo trường": "Create school",
    "Máy ghi trực tuyến": "Online recorder",
    "Chưa mở được tệp. Vui lòng thử lại.": "Could not open the file. Try again.",
    "Chưa truyền được tệp. Vui lòng thử lại.": "Could not transfer the file. Try again.",
    "Kết nối đang bận; vui lòng thử lại": "The connection is busy. Try again.",
    "Kho video chưa phản hồi. Vui lòng thử lại.": "Video storage is not responding. Try again.",
    "Kích thước tệp không hợp lệ.": "Invalid file size.",
    "Liên kết đã hết hạn hoặc không còn hiệu lực.": "This link has expired or is no longer valid.",
    "Chưa đồng bộ được cấu hình máy ghi": "The recorder settings have not synced yet.",
    "Website chưa đăng ký được máy ghi": "The website could not register the recorder.",
    "Mã ghép đã dùng hoặc website chưa khởi tạo trường học": "The pairing code has been used or the school is not set up yet.",
    "Mã ghép không hợp lệ, đã hết hạn hoặc chưa đồng bộ đến website": "The pairing code is invalid, expired, or has not synced to the website yet.",
    "Máy ghi không nhận lớp mới": "This recorder is not accepting new classes.",
    "Giao diện quản trị": "Administrator appearance",
    "Dùng màu chung": "Use default color",
    "Dùng màu chung cho %s": "Use the default color for %s",
    "Khôi phục màu mặc định": "Reset default colors",
    "Màu dùng chung": "Global colors",
    "Màu nhấn theo mục": "Section accent colors",
    "Màu nút chính": "Primary button color",
    "Nền menu": "Sidebar background",
    "Nền trang": "Page background",
    "Tiêu đề bảng": "Table header",
    "Phân quyền": "Permissions",
    "Mã tài khoản": "Account code",
    "Thêm quản trị viên": "Add administrator",
    "Màu giao diện không hợp lệ": "Invalid interface color",
    "Lưu giao diện quản trị": "Save administrator appearance",
    "Đã lưu thay đổi.": "Changes saved.",
    "Đang tải danh sách tài khoản…": "Loading accounts…",
    "Không có tài khoản phù hợp bộ lọc.": "No accounts match these filters.",
    "Ghi bằng Máy ghi trực tuyến.": "Recorded by the online recorder.",
})
translation_file.write_text(json.dumps(translations, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
replace("cloud_recording.go",
        "\t\t\tbody, _ := json.Marshal(map[string]string{\"site\": cfg.CloudRecording.Site,",
        "\t\t\tprovider := a.meetRecorder(ctx, v.Meeting, cfg.CloudRecording, true)\n"
        "\t\t\tif !provider.ready() { return }\n"
        "\t\t\tbody, _ := json.Marshal(map[string]string{\"site\": provider.Site,")
replace("cloud_recording.go", 'strings.TrimRight(cfg.CloudRecording.Origin, "/")', 'strings.TrimRight(provider.Origin, "/")')
replace("cloud_recording.go", "if err != nil || !cfg.CloudRecording.ready() || !cfg.R2.Enabled || !validControlOrigin(a.origin) {",
        "if err != nil || (!cfg.CloudRecording.ready() && !hasRetiredMeetRecorders()) || !cfg.R2.Enabled || !validControlOrigin(a.origin) {")
replace("cloud_recording.go", '\"Bearer \"+cfg.CloudRecording.Token', '\"Bearer \"+provider.Token')
replace("cloud_recording.go", '\tif err != nil || !cfg.CloudRecording.ready() || !cloudID.MatchString(meeting)',
        '\tprovider := a.meetRecorder(r.Context(), meeting, cfg.CloudRecording, false)\n'
        '\tif err != nil || !provider.ready() || !cloudID.MatchString(meeting)')
replace("cloud_recording.go", 'cloudMAC(cfg.CloudRecording.Token, "job', 'cloudMAC(provider.Token, "job')

# Keep protocol names and machine-readable error codes stable. Change the copy
# that learners, teachers, and school administrators can see.
messages = {
    "SFU từ chối phát media": "Chưa phát được âm thanh hoặc hình ảnh",
    "Đang chờ SFU · sẽ tự thử lại…": "Đang chờ kết nối · hệ thống sẽ thử lại…",
    "SFU trả thiếu các luồng nhận": "Chưa nhận đủ luồng âm thanh và hình ảnh",
    "SFU chưa chấp nhận kết nối nhận": "Chưa thiết lập được kết nối nhận",
    "Đang chuyển sang SFU dự phòng…": "Đang thử kết nối dự phòng…",
    "SFU chưa sẵn sàng; hệ thống sẽ tự thử lại": "Kết nối Live chưa sẵn sàng; hệ thống sẽ thử lại",
    "SFU chưa sẵn sàng hoặc credential đã gán không còn hợp lệ; kiểm tra cấu hình hệ thống": "Kết nối Live chưa sẵn sàng. Vui lòng liên hệ quản trị.",
    "SFU đã chuyển; đang kết nối lại": "Đang kết nối lại phòng học",
    "Invalid SFU operation": "Thao tác kết nối không hợp lệ",
    "SFU subscription busy; retry": "Kết nối đang bận; vui lòng thử lại",
    "Đã chuyển SFU dự phòng; đang kết nối lại": "Đang kết nối lại phòng học",
    "SFU returned no session": "Chưa tạo được phiên kết nối",
    "Chưa đọc được phiên SFU": "Chưa đọc được phiên Live",
    "Chưa có SFU sẵn sàng": "Kết nối Live chưa sẵn sàng",
    "SFU chưa sẵn sàng": "Kết nối Live chưa sẵn sàng",
    "Không kiểm tra được SFU dự phòng": "Chưa kiểm tra được kết nối dự phòng",
    "Không kết nối được SFU": "Chưa kết nối được phòng học",
    "Phiên SFU đã đổi": "Phiên kết nối đã đổi",
    "SFU không trả phiên": "Chưa tạo được phiên kết nối",
    "Không có kết nối SFU": "Không kết nối phòng học thật",
    "Cloudflare Containers": "Máy ghi trực tuyến",
    "Quyền ghi hình Cloudflare không hợp lệ": "Quyền ghi hình không hợp lệ",
    "Cấu hình SFU, R2, VPS": "Cấu hình kết nối Live, lưu trữ và máy chủ",
    "R2 is not configured": "Kho video chưa được thiết lập",
    "Cần bật R2 trong quản trị để lưu video.": "Kho video chưa được thiết lập.",
    "Đang xác minh bản ghi trên R2…": "Đang xác minh bản ghi…",
    "Đã lưu bản ghi vào R2": "Đã lưu bản ghi",
    "Tiếp tục tải lên R2": "Tiếp tục tải bản ghi",
    "R2 dùng chung cho mọi phương thức": "Mọi phương thức dùng chung kho video",
    "nếu R2 đang bật": "nếu kho lưu trữ đang bật",
    "File video được dọn khỏi R2 tự động.": "Tệp video được dọn tự động.",
    "file R2 chờ xóa": "tệp chờ xóa",
    "Kho R2 đã đổi; kiểm tra đúng tài khoản và bucket ban đầu.": "Kho video đã đổi. Vui lòng liên hệ quản trị.",
    "Chưa đọc được video gốc trên R2.": "Chưa đọc được video gốc.",
    "R2 chưa sao chép được video; kiểm tra quyền truy cập rồi thử lại.": "Chưa sao chép được video. Vui lòng thử lại.",
    "kiểm tra R2 rồi thử lại.": "vui lòng thử lại.",
    "Tải video thật cần cấu hình R2.": "Kho video chưa sẵn sàng.",
    "hoặc cấu hình R2 thay đổi": "hoặc kho video đã đổi",
    "Không xác minh được bản ghi trên R2": "Không xác minh được bản ghi",
    "Cấu hình R2 không khớp video": "Kho lưu trữ không khớp với video",
    "File R2 được dọn tự động": "Tệp video được dọn tự động",
}

for path in [
    *(api / "../web/src").glob("*.tsx"), *(api / "../web/src").glob("*.ts"),
    *(api / "../web/src").glob("*.json"), *api.glob("*.go"),
]:
    old = path.read_text(encoding="utf-8")
    new = old
    for previous, current in messages.items():
        new = new.replace(previous, current)
    if path.name in {"school-english.json", "academy-english-extra.json"}:
        entries = json.loads(new)
        new = json.dumps({
            k: re.sub(r"\b(?:SFU|R2|Cloudflare Containers)\b",
                      lambda match: {"SFU": "live connection", "R2": "video storage",
                                     "Cloudflare Containers": "online recorder"}[match[0]], v)
            for k, v in entries.items()
        }, ensure_ascii=False, indent=2) + "\n"
    if new != old:
        path.write_text(new, encoding="utf-8")

subprocess.run(
    ["git", "apply", "--whitespace=error", str(root / "runtime/school-admin.patch"),
     str(root / "runtime/school-network.patch")],
    cwd=api.resolve().parents[2],
    check=True,
)
