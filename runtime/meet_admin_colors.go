package main

import "regexp"

type meetAdminColors struct {
	Sidebar     string            `json:"sidebar,omitempty"`
	Background  string            `json:"background,omitempty"`
	Primary     string            `json:"primary,omitempty"`
	TableHeader string            `json:"table_header,omitempty"`
	Sections    map[string]string `json:"sections,omitempty"`
}

var meetAdminColor = regexp.MustCompile(`^#[0-9a-fA-F]{6}$`)

func (colors *meetAdminColors) valid() bool {
	if colors == nil {
		return true
	}
	for _, color := range []string{colors.Sidebar, colors.Background, colors.Primary, colors.TableHeader} {
		if color != "" && !meetAdminColor.MatchString(color) {
			return false
		}
	}
	for section, color := range colors.Sections {
		switch section {
		case "overview", "admin", "attendance", "accounts", "configuration", "settings", "notices", "help", "audit":
			if !meetAdminColor.MatchString(color) {
				return false
			}
		default:
			return false
		}
	}
	return true
}
