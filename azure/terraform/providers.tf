provider "azurerm" {
  environment                     = local.azurerm_environment
  tenant_id                       = local.config.tenant_id
  subscription_id                 = try(local.config.provider_subscription_id, null)
  resource_provider_registrations = "none"

  features {
    subscription {
      prevent_cancellation_on_destroy = true
    }
  }
}

provider "azuread" {
  environment = local.azuread_environment
  tenant_id   = local.config.tenant_id
}

provider "azapi" {
  environment = local.azurerm_environment
  tenant_id   = local.config.tenant_id
}
