locals {
  common_tags = {
    Project   = var.project_name
    ManagedBy = "terraform"
  }
}

module "network" {
  source = "./modules/network"

  project_name             = var.project_name
  vpc_cidr                 = var.vpc_cidr
  public_subnet_cidrs      = var.public_subnet_cidrs
  private_app_subnet_cidrs = var.private_app_subnet_cidrs
  private_db_subnet_cidrs  = var.private_db_subnet_cidrs
  common_tags              = local.common_tags
}

module "security" {
  source = "./modules/security"

  project_name = var.project_name
  vpc_id       = module.network.vpc_id
  app_port     = var.app_port
  db_port      = var.db_port
  common_tags  = local.common_tags
}

module "alb" {
  source = "./modules/alb"

  project_name      = var.project_name
  vpc_id            = module.network.vpc_id
  public_subnet_ids = module.network.public_subnet_ids
  security_group_id = module.security.alb_sg_id
  app_port          = var.app_port
  common_tags       = local.common_tags
  health_check_path = "/health"
}

module "database" {
  source = "./modules/database"

  project_name          = var.project_name
  private_db_subnet_ids = module.network.private_db_subnet_ids
  db_sg_id              = module.security.db_sg_id
  common_tags           = local.common_tags
}

module "compute" {
  source = "./modules/compute"

  project_name           = var.project_name
  instance_type          = var.instance_type
  asg_min                = var.asg_min
  asg_desired            = var.asg_desired
  asg_max                = var.asg_max
  private_app_subnet_ids = module.network.private_app_subnet_ids
  app_sg_id              = module.security.app_sg_id
  target_group_arn       = module.alb.target_group_arn
  db_secret_arn          = module.database.secret_arn
  common_tags            = local.common_tags
  app_port               = var.app_port
  db_endpoint            = module.database.endpoint
}