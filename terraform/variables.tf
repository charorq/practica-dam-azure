variable "location" {
  description = "Región de Azure (West Europe o France Central soportan embeddings multimodales)"
  type        = string
  default     = "francecentral"
}

variable "resource_group_name" {
  description = "Nombre del grupo de recursos para la práctica"
  type        = string
  default     = "rg-dam-vehiculos"
}

variable "container_name" {
  description = "Nombre del contenedor privado en Blob Storage"
  type        = string
  default     = "catalogo-vehiculos"
}

variable "index_name" {
  description = "Nombre del índice en Azure AI Search"
  type        = string
  default     = "indice-vehiculos"
}