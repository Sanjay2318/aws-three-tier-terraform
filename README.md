# Three-Tier Application on AWS with Terraform

A production-style three-tier architecture on AWS, defined entirely as Terraform code: a public load balancer, an auto-scaling app tier in private subnets, and an isolated, encrypted MySQL database. Everything builds from an empty account with `terraform apply` and tears down with `terraform destroy`.

## Architecture

```mermaid
flowchart TB
    internet([Internet]) --> igw["Internet Gateway"]
    igw --> alb["Application Load Balancer<br/>public subnets, 2 AZs"]
    alb -->|"HTTP 80"| asg
    subgraph asg["Auto Scaling Group: private app subnets, 2 AZs"]
        ec2a["EC2 instance, AZ a"]
        ec2b["EC2 instance, AZ b"]
    end
    asg -->|"MySQL 3306"| rds[("RDS MySQL<br/>private DB subnets, encrypted")]
    asg -.->|"outbound only"| nat["NAT Gateway<br/>public subnet"]
    nat -.-> igw
    asg -.->|"GetSecretValue via IAM role"| sm["Secrets Manager<br/>DB credentials"]
```

| Tier | Where it lives | What it does |
|---|---|---|
| Web | Public subnets in 2 AZs | Application Load Balancer receives internet traffic |
| App | Private subnets in 2 AZs | EC2 instances in an Auto Scaling Group serve the app |
| Data | Isolated private subnets in 2 AZs | RDS MySQL, reachable only from the app tier |

### Network layout

| Subnet | CIDR | Route to the internet |
|---|---|---|
| Public (x2) | 10.0.1.0/24, 10.0.2.0/24 | Internet Gateway (two-way) |
| Private app (x2) | 10.0.11.0/24, 10.0.12.0/24 | NAT Gateway (outbound only) |
| Private DB (x2) | 10.0.21.0/24, 10.0.22.0/24 | None |

![Network resource map](docs/images/vpc-resource-map.png)
![VPC resources](docs/images/vpc-resource.png)

## Design decisions

- **Security groups reference each other, not IP ranges.** The ALB group accepts port 80 from the internet, the app group accepts traffic only from the ALB group, and the database group accepts MySQL only from the app group. Auto Scaling changes instance IPs constantly, so IP-based rules would break.
- **No SSH and no key pairs.** Servers are reached through AWS Systems Manager Session Manager using an IAM role, so no inbound management port exists.
- **No password in the code.** RDS generates the master password (`manage_master_user_password`) and stores it in Secrets Manager. The app role can read that one secret and nothing else. The password never appears in code or in Terraform state.
- **IMDSv2 required** on all instances.
- **Rolling deployments.** Changing the launch template triggers an instance refresh that replaces servers one at a time, keeping at least 50% healthy, so the page keeps serving.
- **Remote state with locking.** State lives in a versioned S3 bucket, with a DynamoDB table preventing concurrent changes.
- **Five reusable modules** (`network`, `security`, `alb`, `compute`, `database`) wired together in the root `main.tf`, each taking inputs and exposing outputs.

![Security group rules](docs/images/securityGroup.png)

## Repository structure

```
.
├── main.tf          # wires the modules together
├── variables.tf     # root inputs
├── outputs.tf       # ALB address, DB endpoint, secret ARN
├── versions.tf      # providers and the S3 backend
└── modules/
    ├── network/     # VPC, subnets, IGW, NAT, route tables
    ├── security/    # security groups and rules
    ├── alb/         # load balancer, target group, listener
    ├── compute/     # IAM role, launch template, ASG, scaling policy
    └── database/    # DB subnet group and RDS instance
```

## Deploy it yourself

**Prerequisites:** an AWS account, the AWS CLI configured with a user that can create these resources, and Terraform 1.5 or newer.

1. **Create the state backend once** (bucket names are global, so choose your own):

   ```bash
   aws s3api create-bucket --bucket YOUR-BUCKET --region ap-south-1 --create-bucket-configuration LocationConstraint=ap-south-1
   aws s3api put-bucket-versioning --bucket YOUR-BUCKET --versioning-configuration Status=Enabled
   aws dynamodb create-table --table-name terraform-locks --attribute-definitions AttributeName=LockID,AttributeType=S --key-schema AttributeName=LockID,KeyType=HASH --billing-mode PAY_PER_REQUEST --region ap-south-1
   ```

2. Put your bucket name in the `backend "s3"` block in `versions.tf`.
3. Build it:

   ```bash
   terraform init
   terraform plan
   terraform apply
   ```

   The database takes several minutes to create.

4. Test it. `terraform output alb_dns_name` prints the address. Requesting it repeatedly shows different instance IDs from both Availability Zones.
5. **Tear it down when you finish.** The NAT Gateway, load balancer and database bill by the hour:

   ```bash
   terraform destroy
   ```

## Verification

**Load balancing across two AZs.** Both servers pass health checks, and requests alternate between them.

![App page](docs/images/app-01.png)
![Healthy targets](docs/images/tg-group-healthy.png)
![ASG instances in two AZs](docs/images/autoscale.png)

**Auto Scaling.** During a rolling instance refresh, boot-time CPU on new servers pushed average CPU over the 50% target. The `AlarmHigh` alarm fired and target tracking scaled the group from 2 to 4 instances without any manual action.

![Scale-out activity](docs/images/asg-activityHistory.png)
![Four instances](docs/images/asg-instance.png)
![CloudWatch alarm](docs/images/cloudWatchAlarm.png)
![CloudWatch alarm history](docs/images/AlarmCloudWatch.png)

**Database reachable only from the app tier.** From an app server, the credentials are fetched from Secrets Manager using the instance role and used to query the private database.

![Database connection](docs/images/rds.png)

*The screenshots above were taken from the first build, before the code was refactored into modules. The modular version was then verified separately with a full `terraform apply` from an empty state: 39 resources created, both targets healthy, and traffic served from both AZs.*

## What I learned

- Boot-time CPU counted as load. My own scaling policy scaled out during a rolling refresh, so I added `estimated_instance_warmup` to make the autoscaler ignore new instances while they start.
- Terraform removes the default allow-all egress rule from security groups, so every tier that must make outbound calls needs an explicit rule.
- The autoscaler owns the instance count, so the ASG uses `ignore_changes` on `desired_capacity` to stop Terraform from resetting it.

## What I would change for production

- HTTPS on the load balancer with an ACM certificate, and an HTTP-to-HTTPS redirect.
- One NAT Gateway per AZ, so a single AZ failure doesn't cut off outbound access.
- `multi_az = true` on the database, `deletion_protection = true`, and a final snapshot on destroy.
- A current MySQL version (the database module takes an `engine_version` input; check which versions RDS currently offers in your region).
- Scoped-down IAM permissions for the deploying user, and OIDC or roles instead of long-lived access keys.
- The newer S3-native state locking (`use_lockfile`), which replaces the deprecated DynamoDB table.