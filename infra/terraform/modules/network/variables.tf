variable "name" { type = string }
variable "region" { type = string }
variable "availability_zones" { type = list(string) }
variable "nat_count" {
  type = number
  validation {
    condition     = contains([1, 2], var.nat_count)
    error_message = "NAT count must be 1 or 2."
  }
}
