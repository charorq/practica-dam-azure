terraform {
  required_version = ">= 1.5.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
    local = {
      source  = "hashicorp/local"
      version = "~> 2.5"
    }
  }
}

provider "azurerm" {
  features {}
}

resource "random_string" "suffix" {
  length  = 6
  special = false
  upper   = false
}

# 1. Grupo de recursos
resource "azurerm_resource_group" "rg" {
  name     = var.resource_group_name
  location = var.location
}

# 2. Azure Blob Storage (Standard LRS - 5 GB gratis)
resource "azurerm_storage_account" "storage" {
  name                            = "damvehiculos${random_string.suffix.result}"
  resource_group_name             = azurerm_resource_group.rg.name
  location                        = azurerm_resource_group.rg.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = true
}

resource "azurerm_storage_container" "fotos" {
  name                  = var.container_name
  storage_account_id    = azurerm_storage_account.storage.id
  container_access_type = "private"
}

# 3. Azure AI Vision (Plan Free F0 - 5.000 transacciones/mes gratis)
resource "azurerm_cognitive_account" "vision" {
  name                  = "vision-dam-${random_string.suffix.result}"
  location              = azurerm_resource_group.rg.location
  resource_group_name   = azurerm_resource_group.rg.name
  kind                  = "ComputerVision"
  sku_name              = "F0"
  custom_subdomain_name = "vision-dam-${random_string.suffix.result}"
}

# 4. Azure AI Translator (Plan Free F0 - 2 millones de caracteres/mes gratis)
resource "azurerm_cognitive_account" "translator" {
  name                  = "translator-dam-${random_string.suffix.result}"
  location              = azurerm_resource_group.rg.location
  resource_group_name   = azurerm_resource_group.rg.name
  kind                  = "TextTranslation"
  sku_name              = "F0"
  custom_subdomain_name = "translator-dam-${random_string.suffix.result}"
}

# 5. Azure AI Search (Plan Free - 0 EUR/mes permanente, 50 MB)
resource "azurerm_search_service" "search" {
  name                = "search-dam-${random_string.suffix.result}"
  resource_group_name = azurerm_resource_group.rg.name
  location            = azurerm_resource_group.rg.location
  sku                 = "free"
}

# 6. Generación automática del archivo .env
resource "local_file" "env_file" {
  filename        = "${path.module}/../.env"
  file_permission = "0600"
  content         = <<-EOT
    AZURE_STORAGE_ACCOUNT_NAME=${azurerm_storage_account.storage.name}
    AZURE_STORAGE_ACCOUNT_KEY=${azurerm_storage_account.storage.primary_access_key}
    AZURE_STORAGE_CONTAINER=${azurerm_storage_container.fotos.name}
    AZURE_VISION_ENDPOINT=${azurerm_cognitive_account.vision.endpoint}
    AZURE_VISION_KEY=${azurerm_cognitive_account.vision.primary_access_key}
    AZURE_TRANSLATOR_ENDPOINT=https://api.cognitive.microsofttranslator.com
    AZURE_TRANSLATOR_KEY=${azurerm_cognitive_account.translator.primary_access_key}
    AZURE_TRANSLATOR_REGION=${azurerm_resource_group.rg.location}
    AZURE_SEARCH_ENDPOINT=https://${azurerm_search_service.search.name}.search.windows.net
    AZURE_SEARCH_KEY=${azurerm_search_service.search.primary_key}
    AZURE_SEARCH_INDEX=${var.index_name}
  EOT
}