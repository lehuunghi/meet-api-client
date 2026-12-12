package main

import (
	"bytes"
	"context"
	"crypto/subtle"
	"database/sql"
	"encoding/json"
	"net/http"
	"os"
	"time"

	"github.com/redis/go-redis/v9"
)

type nativeMeetRecorder struct {
	ID             string `json:"id"`
	Name           string `json:"name"`
	Enabled        bool   `json:"enabled"`
	EnrollmentHash string `json:"enrollmentHash"`
	ExpiresAt      int64  `json:"expiresAt"`
}

func (a *app) enrollNativeMeetRecorder(w http.ResponseWriter, r *http.Request, code, platform, version string) bool {
	if os.Getenv("MEET_CENTRAL_URL") == "" {
		return false
	}
	config, err := centralConfig()
	if err != nil || !config.runtimeAllowed() {
		problem(w, http.StatusServiceUnavailable, "Chưa đồng bộ được cấu hình máy ghi")
		return true
	}
	if config.NativeRecorders == nil {
		return false
	}
	codeHash := digest(code)
	for _, node := range config.NativeRecorders {
		if !node.Enabled || node.ExpiresAt <= time.Now().Unix() ||
			subtle.ConstantTimeCompare([]byte(codeHash), []byte(node.EnrollmentHash)) != 1 {
			continue
		}
		token := uid() + uid()
		result, err := a.db.ExecContext(r.Context(), `INSERT IGNORE INTO recorder_nodes
			(id,school_id,name,token_hash,platform,version,last_seen)
			SELECT ?,id,?,?,?,?,UTC_TIMESTAMP(6) FROM schools WHERE (SELECT COUNT(*) FROM schools)=1`,
			node.ID, node.Name, digest(token), platform, version)
		if err != nil {
			problem(w, http.StatusServiceUnavailable, "Website chưa đăng ký được máy ghi")
			return true
		}
		if changed, err := result.RowsAffected(); err != nil || changed != 1 {
			problem(w, http.StatusConflict, "Mã ghép đã dùng hoặc website chưa khởi tạo trường học")
			return true
		}
		w.Header().Set("Cache-Control", "no-store")
		send(w, http.StatusCreated, map[string]string{"id": node.ID, "token": token})
		return true
	}
	problem(w, http.StatusForbidden, "Mã ghép không hợp lệ, đã hết hạn hoặc chưa đồng bộ đến website")
	return true
}

func allowNativeMeetRecorder(nodeID string) (centralSiteConfig, bool) {
	if os.Getenv("MEET_CENTRAL_URL") == "" {
		return centralSiteConfig{}, true
	}
	config, err := centralConfig()
	if err != nil || !config.runtimeAllowed() {
		return config, false
	}
	if config.NativeRecorders == nil {
		return config, true
	}
	for _, node := range config.NativeRecorders {
		if node.ID == nodeID {
			return config, node.Enabled
		}
	}
	return config, false
}

func nextNativeRecorder(pool []nativeMeetRecorder, ready map[string]bool, last string) string {
	start := 0
	for index, node := range pool {
		if node.ID == last {
			start = index + 1
			break
		}
	}
	for offset := range pool {
		node := pool[(start+offset)%len(pool)]
		if node.Enabled && ready[node.ID] {
			return node.ID
		}
	}
	return ""
}

func (a *app) takeNativeRecorderTurn(ctx context.Context, config centralSiteConfig, school, nodeID string) (func(), bool) {
	if !config.Allocation.RecorderRoundRobin || len(config.NativeRecorders) < 2 {
		return func() {}, true
	}
	if err := a.cache.Set(ctx, "meet-recorder-ready:"+nodeID, "1", 15*time.Second).Err(); err != nil {
		return nil, false
	}
	lock := "meet-recorder-allocation:" + school
	token := uid()
	if ok, err := a.cache.SetNX(ctx, lock, token, 12*time.Second).Result(); err != nil || !ok {
		return nil, false
	}
	release := func() { a.cache.Eval(context.WithoutCancel(ctx), releaseRecordingLease, []string{lock}, token) }
	pipe := a.cache.Pipeline()
	ready := make([]*redis.IntCmd, len(config.NativeRecorders))
	busy := make([]*redis.IntCmd, len(config.NativeRecorders))
	for index, node := range config.NativeRecorders {
		ready[index] = pipe.Exists(ctx, "meet-recorder-ready:"+node.ID)
		busy[index] = pipe.Exists(ctx, "recorder-node-job:"+node.ID)
	}
	if _, err := pipe.Exec(ctx); err != nil {
		release()
		return nil, false
	}
	available := make(map[string]bool, len(config.NativeRecorders))
	for index, node := range config.NativeRecorders {
		available[node.ID] = ready[index].Val() == 1 && busy[index].Val() == 0
	}
	last := a.cache.Get(ctx, "meet-recorder-cursor:"+school).Val()
	if nextNativeRecorder(config.NativeRecorders, available, last) != nodeID {
		release()
		return nil, false
	}
	return release, true
}

func (a *app) recordNativeRecorderTurn(ctx context.Context, config centralSiteConfig, school, node string) {
	if config.Allocation.RecorderRoundRobin {
		a.cache.Set(ctx, "meet-recorder-cursor:"+school, node, 0)
	}
}

func (a *app) reportNativeMeetRecorders(ctx context.Context) {
	if os.Getenv("MEET_CENTRAL_URL") == "" {
		return
	}
	ticker := time.NewTicker(30 * time.Second)
	defer ticker.Stop()
	for {
		config, err := centralConfig()
		if err == nil && config.runtimeAllowed() && len(config.NativeRecorders) > 0 {
			a.sendNativeRecorderStatus(ctx, config)
		}
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
		}
	}
}

func (a *app) sendNativeRecorderStatus(ctx context.Context, config centralSiteConfig) {
	type status struct {
		ID       string `json:"id"`
		Platform string `json:"platform"`
		Version  string `json:"version"`
		LastSeen int64  `json:"lastSeen"`
		Busy     bool   `json:"busy"`
	}
	nodes := make([]status, 0, len(config.NativeRecorders))
	for _, entry := range config.NativeRecorders {
		node := status{ID: entry.ID}
		err := a.db.QueryRowContext(ctx, `SELECT platform,version,COALESCE(CAST(UNIX_TIMESTAMP(last_seen) AS SIGNED),0)
			FROM recorder_nodes WHERE id=?`, entry.ID).Scan(&node.Platform, &node.Version, &node.LastSeen)
		if err == sql.ErrNoRows {
			continue
		}
		if err != nil {
			return
		}
		node.Busy = a.cache.Exists(ctx, "recorder-node-job:"+node.ID).Val() == 1
		nodes = append(nodes, node)
	}
	if len(nodes) > 0 {
		raw, err := json.Marshal(map[string]any{"nodes": nodes})
		if err == nil {
			postMeetWebsiteStatus(ctx, config.ID, "/v1/native-recorder-status", bytes.NewReader(raw))
		}
	}
}

func meetSFURoundRobin() bool {
	if os.Getenv("MEET_CENTRAL_URL") == "" {
		return true
	}
	config, err := centralConfig()
	return err != nil || config.Allocation.SFURoundRobin == nil || *config.Allocation.SFURoundRobin
}

func meetDefaultRecordingMode() string {
	if os.Getenv("MEET_CENTRAL_URL") != "" {
		config, err := centralConfig()
		if err == nil {
			switch config.Recording.Mode {
			case "cluster", "browser", "none":
				return config.Recording.Mode
			}
		}
	}
	return ""
}
