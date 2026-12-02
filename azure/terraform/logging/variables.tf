variable "config_file" {
  description = "Path to the JSON file that holds every tenant-specific value. See config.example.json and ../README.md."
  type        = string
  default     = "config.json"
}
