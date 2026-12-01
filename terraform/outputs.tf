output "resource_group" {
  value = azurerm_resource_group.rg.name
}

output "storage_account_name" {
  value = azurerm_storage_account.storage.name
}

output "vision_endpoint" {
  value = azurerm_cognitive_account.vision.endpoint
}

output "translator_region" {
  value = azurerm_resource_group.rg.location
}

output "search_endpoint" {
  value = "https://${azurerm_search_service.search.name}.search.windows.net"
}

output "storage_account_key" {
  value     = azurerm_storage_account.storage.primary_access_key
  sensitive = true
}

output "vision_key" {
  value     = azurerm_cognitive_account.vision.primary_access_key
  sensitive = true
}

output "translator_key" {
  value     = azurerm_cognitive_account.translator.primary_access_key
  sensitive = true
}

output "search_key" {
  value     = azurerm_search_service.search.primary_key
  sensitive = true
}