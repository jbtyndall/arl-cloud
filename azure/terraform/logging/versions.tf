terraform {
  required_version = ">= 1.6.0"

  # Partial configuration. Values come from backend.hcl: terraform init "-backend-config=backend.hcl"
  backend "azurerm" {}

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }
}
