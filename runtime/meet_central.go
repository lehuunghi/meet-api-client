package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/url"
	"os"
	"strings"
	"time"

	"github.com/redis/go-redis/v9"
)

type centralRecorder struct {
	Origin string `json:"origin"`
	Token  string `json:"token"`
}

type centralSiteConfig struct {
	ID          string `json:"id"`
	Domain      string `json:"domain"`
	Enabled     bool   `json:"enabled"`
	LiveEnabled *bool  `json:"liveEnabled"`
	Revision    int    `json:"revision"`
	AppID       string `json:"appId"`
	ExpiresOn   string `json:"expiresOn"`
	Revoked     bool   `json:"revoked"`
	Allocation  struct {
		SFURoundRobin      *bool `json:"sfuRoundRobin"`
		RecorderRoundRobin bool  `json:"recorderRoundRobin"`
	} `json:"allocation"`
	NativeRecorders []nativeMeetRecorder `json:"nativeRecorders"`
	SFUs            []struct {
		AppID          string `json:"appId"`
		AppSecret      string `json:"appSecret"`
		Weight         int    `json:"weight"`
		Enabled        bool   `json:"enabled"`
		MonthlyLimitGB int    `json:"monthlyLimitGB"`
		MaxRooms       int    `json:"maxRooms"`
	} `json:"sfus"`
	Recording struct {
		Mode          string `json:"mode"`
		Allowed       *bool  `json:"allowed"`
		RetentionDays int    `json:"retentionDays"`
		Storage       *struct {
			Account string `json:"account"`
			Bucket  string `json:"bucket"`
			Access  string `json:"access"`
			Secret  string `json:"secret"`
		} `json:"storage"`
		Recorder         *centralRecorder  `json:"recorder"`
		Recorders        []centralRecorder `json:"recorders"`
		RetiredRecorders []centralRecorder `json:"retiredRecorders"`
	} `json:"recording"`
}

func (a *app) centralSetupClosed(req *http.Request) bool {
	if os.Getenv("MEET_CENTRAL_URL") == "" {
		return false
	}
	var exists bool
	err := a.db.QueryRowContext(req.Context(), "SELECT EXISTS (SELECT 1 FROM schools)").Scan(&exists)
	return err != nil || exists
}

func centralConfig() (centralSiteConfig, error) {
	var config centralSiteConfig
	raw, err := os.ReadFile(os.Getenv("MEET_CENTRAL_CONFIG"))
	if err != nil {
		return config, err
	}
	err = json.Unmarshal(raw, &config)
	if err == nil && (config.ID == "" || config.Revision < 1 || (config.SFUs == nil && config.AppID == "")) {
		err = errors.New("invalid central site config")
	}
	return config, err
}

func loadSettings() (systemSettings, error) {
	settings, err := loadLocalSettings()
	if err != nil || os.Getenv("MEET_CENTRAL_URL") == "" {
		return settings, err
	}
	config, err := centralConfig()
	if err != nil {
		return settings, err
	}
	if settings.Platform == "" {
		settings.Platform = "school"
	}
	settings.SFU = nil
	if config.SFUs == nil && config.AppID != "" {
		settings.SFU = []sfuProvider{{ID: "meet-api", Name: "Meet API", AppID: config.AppID,
			Secret: "central-managed", Weight: 1, Enabled: config.Enabled}}
	}
	live := config.Enabled
	if config.LiveEnabled != nil {
		live = *config.LiveEnabled
	}
	live = live && config.runtimeAllowed()
	for i, provider := range config.SFUs {
		id := "meet-api"
		if i != 0 {
			id += "-" + digest(provider.AppID)[:20]
		}
		settings.SFU = append(settings.SFU, sfuProvider{ID: id, Name: provider.AppID, AppID: provider.AppID,
			Secret: "central-managed", Weight: provider.Weight, Enabled: live && provider.Enabled,
			MonthlyLimitGB: provider.MonthlyLimitGB, MaxRooms: provider.MaxRooms})
	}
	settings.RecordingMode = config.Recording.Mode
	if config.Recording.Allowed != nil && !*config.Recording.Allowed {
		settings.RecordingMode = "none"
	}
	settings.Retention = config.Recording.RetentionDays
	settings.R2 = r2Settings{}
	if storage := config.Recording.Storage; storage != nil {
		settings.R2 = r2Settings{Enabled: true, Account: storage.Account, Bucket: storage.Bucket, Access: storage.Access, Secret: storage.Secret}
	}
	settings.CloudRecording = cloudRecordingSettings{}
	if recorder := config.Recording.Recorder; recorder != nil {
		settings.CloudRecording = cloudRecordingSettings{Origin: recorder.Origin, Site: config.ID, Token: recorder.Token}
	}
	return settings, nil
}

func (config centralSiteConfig) runtimeAllowed() bool {
	today := time.Now().UTC().Add(7 * time.Hour).Format("2006-01-02")
	return !config.Revoked && (config.ExpiresOn == "" || today <= config.ExpiresOn)
}

func hasRetiredMeetRecorders() bool {
	if os.Getenv("MEET_CENTRAL_URL") == "" {
		return false
	}
	config, err := centralConfig()
	return err == nil && len(config.Recording.RetiredRecorders) > 0
}

func (a *app) meetRecorder(ctx context.Context, meeting string, primary cloudRecordingSettings, assign bool) cloudRecordingSettings {
	if os.Getenv("MEET_CENTRAL_URL") == "" {
		return primary
	}
	config, err := centralConfig()
	if err != nil || (len(config.Recording.Recorders) == 0 && len(config.Recording.RetiredRecorders) == 0) {
		return primary
	}
	key := "meet-cloud-recorder:" + meeting
	origin, err := a.cache.Get(ctx, key).Result()
	if errors.Is(err, redis.Nil) {
		hadRecording := a.cache.Exists(ctx, "cloud-recording-state:"+meeting).Val() > 0
		origin = primary.Origin
		if hadRecording && len(config.Recording.Recorders) == 0 && len(config.Recording.RetiredRecorders) == 1 {
			origin = config.Recording.RetiredRecorders[0].Origin
		}
		if assign && !hadRecording {
			score := ""
			for _, node := range config.Recording.Recorders {
				if next := digest(meeting + ":" + node.Origin); next > score {
					score, origin = next, node.Origin
				}
			}
		}
		if origin == "" {
			return cloudRecordingSettings{}
		}
		if assign {
			created, err := a.cache.SetNX(ctx, key, origin, 48*time.Hour).Result()
			if err != nil {
				return cloudRecordingSettings{}
			}
			if !created {
				origin = a.cache.Get(ctx, key).Val()
			}
		}
	} else if err != nil {
		return cloudRecordingSettings{}
	}
	for _, node := range append(config.Recording.Recorders, config.Recording.RetiredRecorders...) {
		if node.Origin == origin {
			return cloudRecordingSettings{Origin: node.Origin, Site: config.ID, Token: node.Token}
		}
	}
	return cloudRecordingSettings{}
}

func postMeetWebsiteStatus(ctx context.Context, site, path string, data io.Reader) {
	base, err := url.Parse(os.Getenv("MEET_CENTRAL_URL"))
	if err != nil || base.Scheme != "https" || base.Hostname() == "" || base.User != nil ||
		(base.Path != "" && base.Path != "/") || base.RawQuery != "" || base.Fragment != "" {
		return
	}
	token := secret("MEET_CENTRAL_TOKEN")
	if len(token) != 64 {
		return
	}
	base.Path = path
	client := http.Client{Timeout: 8 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error {
		return http.ErrUseLastResponse
	}}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, base.String(), data)
	if err != nil {
		return
	}
	req.Header.Set("Authorization", "Bearer "+token)
	req.Header.Set("X-Meet-Site", site)
	req.Header.Set("Content-Type", "application/json")
	if response, err := client.Do(req); err == nil {
		response.Body.Close()
	}
}

func (a *app) reportMeetSFUMetrics(ctx context.Context) {
	if os.Getenv("MEET_CENTRAL_URL") == "" {
		return
	}
	report := func() {
		config, err := centralConfig()
		if err != nil || config.Revoked || len(config.SFUs) == 0 {
			return
		}
		var data bytes.Buffer
		if writeSFUBudget(a.db, &data) != nil {
			return
		}
		postMeetWebsiteStatus(ctx, config.ID, "/v1/sfu-metrics", &data)
	}
	ticker := time.NewTicker(5 * time.Minute)
	defer ticker.Stop()
	report()
	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			report()
		}
	}
}

func meetCloudTarget(req *http.Request) error {
	raw := os.Getenv("MEET_CENTRAL_URL")
	if raw == "" {
		return nil
	}
	base, err := url.Parse(raw)
	if err != nil || base.Scheme != "https" || base.Hostname() == "" || base.User != nil ||
		(base.Path != "" && base.Path != "/") || base.RawQuery != "" || base.Fragment != "" {
		return errors.New("invalid MEET_CENTRAL_URL")
	}
	config, err := centralConfig()
	if err != nil {
		return err
	}
	if !config.runtimeAllowed() || (config.LiveEnabled != nil && !*config.LiveEnabled) {
		return errors.New("live service unavailable")
	}
	if req.URL.Scheme != "https" || req.URL.Host != "rtc.live.cloudflare.com" {
		return errors.New("unexpected media endpoint")
	}
	app, _, valid := strings.Cut(strings.TrimPrefix(req.URL.Path, "/v1/apps/"), "/")
	if !valid {
		return errors.New("invalid media application")
	}
	for _, provider := range config.SFUs {
		if provider.AppID == app && provider.AppSecret != "" {
			req.Header.Set("Authorization", "Bearer "+provider.AppSecret)
			return nil
		}
	}
	token := secret("MEET_CENTRAL_TOKEN")
	if len(token) != 64 {
		return errors.New("invalid central credentials")
	}
	req.URL.Scheme, req.URL.Host = base.Scheme, base.Host
	req.URL.Path = "/v1/sfu" + req.URL.Path[3:]
	if req.URL.RawPath != "" {
		req.URL.RawPath = "/v1/sfu" + req.URL.RawPath[3:]
	}
	req.Header.Set("Authorization", "Bearer "+token)
	req.Header.Set("X-Meet-Site", config.ID)
	req.Header.Set("User-Agent", "Meet-API-Client/1.0")
	return nil
}
