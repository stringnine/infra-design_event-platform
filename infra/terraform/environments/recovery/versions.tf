terraform {
  required_version = "= 1.17.2"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "= 6.25.0"
    }
  }
  backend "s3" {}
}

provider "aws" {
  region              = "ap-northeast-2"
  allowed_account_ids = [var.source_config.account_id]
  default_tags {
    tags = { Project = "event-platform", Environment = "recovery", ManagedBy = "terraform" }
  }
}
