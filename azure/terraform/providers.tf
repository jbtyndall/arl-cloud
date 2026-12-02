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

provider "azurerm" {
  alias                           = "cost_export"
  environment                     = local.azurerm_environment
  tenant_id                       = local.config.tenant_id
  subscription_id                 = try(local.config.cost_export.subscription_id, local.config.provider_subscription_id)
  resource_provider_registrations = "none"
  storage_use_azuread             = true

  features {}
}

provider "azuread" {
  environment = local.azuread_environment
  tenant_id   = local.config.tenant_id
}

provider "azapi" {
  environment = local.azurerm_environment
  tenant_id   = local.config.tenant_id
}
