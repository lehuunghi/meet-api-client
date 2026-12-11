package main

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"os"
	"strings"
	"time"

	"golang.org/x/crypto/bcrypt"
)

func (a *app) meetSetupCode(r *http.Request, code string) (bool, error) {
	origin := os.Getenv("MEET_CENTRAL_URL")
	if origin == "" {
		return setupTokenMatches(code), nil
	}
	code = strings.ToLower(strings.TrimSpace(code))
	if len(code) != 64 || strings.Trim(code, "0123456789abcdef") != "" {
		return false, nil
	}
	config, err := centralConfig()
	if err != nil {
		return false, err
	}
	token := secret("MEET_CENTRAL_TOKEN")
	if len(token) != 64 {
		return false, errors.New("missing Meet API credential")
	}
	body, err := json.Marshal(map[string]string{"setupCode": code})
	if err != nil {
		return false, err
	}
	ctx, cancel := context.WithTimeout(r.Context(), 12*time.Second)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, strings.TrimRight(origin, "/")+"/v1/config", strings.NewReader(string(body)))
	if err != nil {
		return false, err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Authorization", "Bearer "+token)
	req.Header.Set("X-Meet-Site", config.ID)
	req.Header.Set("User-Agent", "Meet-API-Client/1.0")
	client := *a.client
	client.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
	resp, err := client.Do(req)
	if err != nil {
		return false, err
	}
	defer resp.Body.Close()
	if resp.StatusCode == http.StatusForbidden && strings.HasPrefix(resp.Header.Get("Content-Type"), "application/json") {
		return false, nil
	}
	if resp.StatusCode != http.StatusOK {
		return false, errors.New("Meet API could not verify website code")
	}
	var result struct {
		Verified bool `json:"verified"`
	}
	err = json.NewDecoder(io.LimitReader(resp.Body, 1024)).Decode(&result)
	return result.Verified, err
}

func (a *app) meetCreateFirstSchool(w http.ResponseWriter, r *http.Request, school firstSchool) {
	if !validateFirstSchool(school) {
		problem(w, 400, "Điền mã trường hợp lệ, tên trường, email viết thường và mật khẩu admin 12–72 byte")
		return
	}
	ctx := r.Context()
	nonce := uid()
	locked, err := a.cache.SetNX(ctx, "setup-save", nonce, 100*time.Second).Result()
	if err != nil || !locked {
		problem(w, 409, "Đang lưu cấu hình, vui lòng thử lại")
		return
	}
	defer a.cache.Eval(context.Background(), `if redis.call('GET',KEYS[1])==ARGV[1] then return redis.call('DEL',KEYS[1]) end return 0`, []string{"setup-save"}, nonce)
	if a.centralSetupClosed(r) {
		problem(w, 403, "Khởi tạo đã kết thúc")
		return
	}
	password, err := bcrypt.GenerateFromPassword([]byte(school.Password), 12)
	if err != nil {
		problem(w, 500, "Password hashing failed")
		return
	}
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		problem(w, 503, "Database unavailable")
		return
	}
	defer tx.Rollback()
	id := uid()
	if _, err = tx.ExecContext(ctx, "INSERT INTO schools(id,slug,name) VALUES(?,?,?)", id, school.Slug, school.Name); err == nil {
		_, err = tx.ExecContext(ctx, "INSERT INTO users(id,school_id,email,name,password_hash,role) VALUES(?,?,?,?,?,'admin')",
			uid(), id, school.Email, "Administrator", password)
	}
	if err != nil {
		problem(w, 409, "Không tạo được trường/admin")
		return
	}
	if err = tx.Commit(); err != nil {
		problem(w, 500, "Chưa tạo được trường; cấu hình đã lưu, hãy thử lại bước khởi tạo")
		return
	}
	if err = migrate(a.db); err != nil {
		problem(w, 500, "Đã khởi tạo; cần chạy lại migrate để cấp ID ngắn")
		return
	}
	_ = os.Remove(configPath("setup-token"))
	a.setupLock(w, r)
}
