variable "config_file" {
  description = "Path to the JSON file that holds every tenant-specific value. See config.example.json and ../README.md."
  type        = string
  default     = "config.json"
}

variable "silent_source_test_name" {
  description = "Test only. A source name that never sends, added to the Entra silent-source alert so it fires once and proves email delivery. Leave empty for normal runs."
  type        = string
  default     = ""
}
