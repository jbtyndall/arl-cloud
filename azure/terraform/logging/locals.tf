locals {
  config = jsondecode(file(var.config_file))

  azurerm_environment = try(local.config.cloud, "usgovernment") == "usgovernment" ? "usgovernment" : "public"

  workspace = local.config.workspace
  storage   = local.config.storage
  tags      = try(local.config.tags, {})
  alerts    = local.config.alerts
  entra     = local.config.entra_diagnostics
}
