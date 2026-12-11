package main

import (
	"context"
	"encoding/json"
	"log/slog"
	"os"
	"strings"
	"time"
)

func centralRecordingFingerprint(cfg systemSettings, origin string) string {
	body, _ := json.Marshal([]any{cfg.R2, cfg.Retention, origin})
	return digest(string(body))
}

func (a *app) centralRecordingPolicyCurrent(cfg systemSettings) bool {
	if os.Getenv("MEET_CENTRAL_URL") == "" {
		return true
	}
	applied, err := os.ReadFile(configPath("central-recording-policy"))
	return err == nil && strings.TrimSpace(string(applied)) == centralRecordingFingerprint(cfg, a.origin)
}

func (a *app) applyCentralRecordingPolicy(ctx context.Context) error {
	cfg, err := loadSettings()
	if err != nil || !cfg.R2.Enabled || a.centralRecordingPolicyCurrent(cfg) {
		return err
	}
	if _, err := os.Stat(configPath("maintenance")); err == nil {
		return nil
	}
	job, cancel := context.WithTimeout(ctx, 45*time.Second)
	defer cancel()
	if err := a.configureBucket(job, cfg.R2, cfg.Retention); err != nil {
		return err
	}
	_, err = a.db.ExecContext(job, `UPDATE recordings SET expires_at=DATE_ADD(created_at,INTERVAL ? DAY)
		WHERE deleted_at IS NULL AND (bucket=? OR bucket='') AND expires_at<>DATE_ADD(created_at,INTERVAL ? DAY)`,
		cfg.Retention, cfg.R2.Bucket, cfg.Retention)
	if err != nil {
		return err
	}
	path := configPath("central-recording-policy")
	if err := os.WriteFile(path+".tmp", []byte(centralRecordingFingerprint(cfg, a.origin)+"\n"), 0600); err != nil {
		return err
	}
	return os.Rename(path+".tmp", path)
}

func (a *app) centralRecordingPolicyLoop(ctx context.Context) {
	if os.Getenv("MEET_CENTRAL_URL") == "" {
		return
	}
	timer := time.NewTicker(time.Minute)
	defer timer.Stop()
	for {
		if err := a.applyCentralRecordingPolicy(ctx); err != nil && ctx.Err() == nil {
			slog.Warn("Meet API recording policy awaiting application", "error_type", "r2_or_database")
		}
		select {
		case <-ctx.Done():
			return
		case <-timer.C:
		}
	}
}
