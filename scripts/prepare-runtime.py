#!/usr/bin/env python3
from pathlib import Path
import json
import shutil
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
shutil.copyfile(root / "runtime/meet_central_test.go", api / "meet_central_test.go")
shutil.copyfile(root / "runtime/meet_setup.go", api / "meet_setup.go")
shutil.copyfile(root / "runtime/meet_recording_policy.go", api / "meet_recording_policy.go")
shutil.copyfile(root / "runtime/meet-setup.tsx", api / "../web/src/setup.tsx")
shutil.copyfile(root / "runtime/meet-school-theme.css", api / "../web/src/meet-school-theme.css")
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
replace("config.go", "func loadSettings() (systemSettings, error) {", "func loadLocalSettings() (systemSettings, error) {")
replace("cloudflare.go", "\tres, e := a.client.Do(req)\n",
        "\tif e = meetCloudTarget(req); e != nil { return nil, e }\n"
        "\tclient := *a.client\n"
        "\tif req.Header.Get(\"X-Meet-Site\") != \"\" {\n"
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
        '\tgo a.retentionLoop(ctx)\n\tgo a.centralRecordingPolicyLoop(ctx)\n')
replace("retention.go", '\tif !cfg.R2.Enabled {\n',
        '\tif !cfg.R2.Enabled || !a.centralRecordingPolicyCurrent(cfg) {\n')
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
    "Khởi tạo đã kết thúc": "Setup is complete.",
    "Chưa xác minh được mã website với Meet API": "Meet API could not verify the website code.",
    "Khởi tạo website": "Set up the website",
    "Website chưa kết nối Meet API.": "The website is not connected to Meet API.",
    "Lấy mã trong Meet API → Website → Chi tiết → Tạo mã website.": "Get a code in Meet API → Website → Details → Generate website code.",
    "Mã website": "Website code",
    "Mã website không hợp lệ hoặc đã hết hạn.": "The website code is invalid or has expired.",
    "Tạo trường và tài khoản quản trị": "Create the school and administrator account",
    "Meet API quản lý SFU, ghi hình, thời hạn lưu và sao lưu R2.": "Meet API manages SFU, recordings, retention, and R2 backups.",
    "Khởi tạo trường": "Create school",
})
translation_file.write_text(json.dumps(translations, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
replace("cloud_recording.go",
        "\t\t\tbody, _ := json.Marshal(map[string]string{\"site\": cfg.CloudRecording.Site,",
        "\t\t\tprovider := a.meetRecorder(ctx, v.Meeting, cfg.CloudRecording, true)\n"
        "\t\t\tif !provider.ready() { return }\n"
        "\t\t\tbody, _ := json.Marshal(map[string]string{\"site\": provider.Site,")
replace("cloud_recording.go", 'strings.TrimRight(cfg.CloudRecording.Origin, "/")', 'strings.TrimRight(provider.Origin, "/")')
replace("cloud_recording.go", '\"Bearer \"+cfg.CloudRecording.Token', '\"Bearer \"+provider.Token')
replace("cloud_recording.go", '\tif err != nil || !cfg.CloudRecording.ready() || !cloudID.MatchString(meeting)',
        '\tprovider := a.meetRecorder(r.Context(), meeting, cfg.CloudRecording, false)\n'
        '\tif err != nil || !provider.ready() || !cloudID.MatchString(meeting)')
replace("cloud_recording.go", 'cloudMAC(cfg.CloudRecording.Token, "job', 'cloudMAC(provider.Token, "job')
