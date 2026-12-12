package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestMeetCentralRoutingAndSettings(t *testing.T) {
	dir := t.TempDir()
	config := filepath.Join(dir, "central.json")
	if err := os.WriteFile(config, []byte(`{"id":"abcdef","domain":"school.edu.vn","appId":"school-sfu","enabled":true,"revision":1,"recording":{"mode":"none","retentionDays":30}}`), 0600); err != nil {
		t.Fatal(err)
	}
	t.Setenv("CONFIG_DIR", dir)
	t.Setenv("MEET_CENTRAL_URL", "https://meet-api.example.org")
	t.Setenv("MEET_CENTRAL_CONFIG", config)
	t.Setenv("MEET_CENTRAL_TOKEN", strings.Repeat("a", 64))
	request, err := http.NewRequest("POST", "https://rtc.live.cloudflare.com/v1/apps/school-sfu/sessions/new", nil)
	if err != nil {
		t.Fatal(err)
	}
	if err = meetCloudTarget(request); err != nil {
		t.Fatal(err)
	}
	if got := request.URL.String(); got != "https://meet-api.example.org/v1/sfu/apps/school-sfu/sessions/new" {
		t.Fatalf("unexpected Worker URL: %q", got)
	}
	if request.Header.Get("X-Meet-Site") != "abcdef" || request.Header.Get("Authorization") != "Bearer "+strings.Repeat("a", 64) {
		t.Fatal("site credentials were not sent to the configured Worker")
	}
	if request.Header.Get("User-Agent") != "Meet-API-Client/1.0" {
		t.Fatal("site client did not identify itself to the configured Worker")
	}
	c, err := loadSettings()
	if err != nil || c.Platform != "school" || len(c.SFU) != 1 || c.SFU[0].AppID != "school-sfu" {
		t.Fatalf("invalid school settings: %v", err)
	}
}

func TestMeetSetupCodeUsesSiteCredential(t *testing.T) {
	code := strings.Repeat("b", 64)
	credential := strings.Repeat("a", 64)
	dir := t.TempDir()
	path := filepath.Join(dir, "central.json")
	if err := os.WriteFile(path, []byte(`{"id":"site-id","domain":"school.edu.vn","sfus":[],"revision":1}`), 0600); err != nil {
		t.Fatal(err)
	}
	t.Setenv("MEET_CENTRAL_CONFIG", path)
	t.Setenv("MEET_CENTRAL_TOKEN", credential)
	server := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		if req.URL.Path != "/v1/config" || req.Method != "POST" || req.Header.Get("Authorization") != "Bearer "+credential ||
			req.Header.Get("X-Meet-Site") != "site-id" || req.Header.Get("User-Agent") != "Meet-API-Client/1.0" {
			t.Error("missing Meet API site authentication")
		}
		var input map[string]string
		if err := json.NewDecoder(req.Body).Decode(&input); err != nil || input["setupCode"] != code {
			t.Error("incorrect website code payload")
		}
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"verified":true}`))
	}))
	defer server.Close()
	t.Setenv("MEET_CENTRAL_URL", server.URL)
	app := &app{client: server.Client()}
	req := httptest.NewRequest("POST", "/api/setup/unlock", nil)
	if valid, err := app.meetSetupCode(req, "site-id"); err != nil || valid {
		t.Fatal("website ID was accepted as a code")
	}
	if valid, err := app.meetSetupCode(req, strings.ToUpper(code)); err != nil || !valid {
		t.Fatalf("website code validation failed: %v", err)
	}
}

func TestMeetUsesLocalMediaCredentialsWhileCentralIsUnavailable(t *testing.T) {
	path := filepath.Join(t.TempDir(), "central.json")
	t.Setenv("MEET_CENTRAL_URL", "https://unavailable.example.org")
	t.Setenv("MEET_CENTRAL_CONFIG", path)
	payload := "{\"id\":\"site-id\",\"domain\":\"school.edu.vn\",\"revision\":1,\"sfus\":[{\"appId\":\"site-app\",\"appSecret\":\"dedicated-secret\",\"enabled\":true}]}"
	if err := os.WriteFile(path, []byte(payload), 0600); err != nil {
		t.Fatal(err)
	}
	req := httptest.NewRequest(http.MethodPost, "https://rtc.live.cloudflare.com/v1/apps/site-app/sessions/new", nil)
	if err := meetCloudTarget(req); err != nil {
		t.Fatal(err)
	}
	if req.URL.Host != "rtc.live.cloudflare.com" || req.Header.Get("Authorization") != "Bearer dedicated-secret" ||
		req.Header.Get("X-Meet-Site") != "" {
		t.Fatal("expected direct provider routing and credentials")
	}
	if err := os.WriteFile(path, []byte(strings.Replace(payload, "\"revision\":1,", "\"revision\":1,\"revoked\":true,", 1)), 0600); err != nil {
		t.Fatal(err)
	}
	if err := meetCloudTarget(req); err == nil {
		t.Fatal("revoked website retained live access")
	}
}

func TestNativeRecorderRotationSkipsUnavailableDevicesAndWraps(t *testing.T) {
	pool := []nativeMeetRecorder{{ID: "a", Enabled: true}, {ID: "b", Enabled: false}, {ID: "c", Enabled: true}}
	online := map[string]bool{"a": true, "b": true, "c": true}
	for _, check := range []struct{ last, expected string }{{"", "a"}, {"a", "c"}, {"c", "a"}} {
		if next := nextNativeRecorder(pool, online, check.last); next != check.expected {
			t.Fatalf("after %s got %s, want %s", check.last, next, check.expected)
		}
	}
	delete(online, "c")
	if next := nextNativeRecorder(pool, online, "a"); next != "a" {
		t.Fatalf("remaining available device omitted: %s", next)
	}
}

func TestMeetNativeRecorderRightsAndRotationAreCached(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "central.json")
	t.Setenv("MEET_CENTRAL_URL", "https://unavailable.example.org")
	t.Setenv("MEET_CENTRAL_CONFIG", path)
	payload := `{"id":"site-id","domain":"school.edu.vn","revision":1,"sfus":[],"recording":{"mode":"cluster"},"allocation":{"sfuRoundRobin":false,"recorderRoundRobin":true},"nativeRecorders":[{"id":"active","enabled":true},{"id":"paused","enabled":false}]}`
	if err := os.WriteFile(path, []byte(payload), 0600); err != nil {
		t.Fatal(err)
	}
	if config, allowed := allowNativeMeetRecorder("active"); !allowed || !config.Allocation.RecorderRoundRobin {
		t.Fatal("active machine lost local authorization")
	}
	for _, device := range []string{"paused", "missing"} {
		if _, allowed := allowNativeMeetRecorder(device); allowed {
			t.Fatalf("%s accepted a new job", device)
		}
	}
	if meetSFURoundRobin() || meetDefaultRecordingMode() != "cluster" {
		t.Fatal("website allocation did not apply the local configuration")
	}
	request := httptest.NewRequest(http.MethodPost, "https://school.edu.vn/api/recorder-agent/enroll", nil)
	response := httptest.NewRecorder()
	if handled := (&app{}).enrollNativeMeetRecorder(response, request, strings.Repeat("f", 64), "linux", "2"); !handled || response.Code != http.StatusForbidden {
		t.Fatal("unknown code did not fail safely before database access")
	}
}
