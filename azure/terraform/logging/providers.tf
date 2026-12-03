provider "azurerm" {
  environment                     = local.azurerm_environment
  tenant_id                       = local.config.tenant_id
  subscription_id                 = local.config.subscription_id
  resource_provider_registrations = "none"
  storage_use_azuread             = true

  features {}
}
