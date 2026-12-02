# Three-Tier Application on AWS with Terraform

A production-style three-tier architecture on AWS, defined entirely as Terraform code: a public load balancer, an auto-scaling app tier in private subnets running a small Flask dashboard, and an isolated, encrypted MySQL database. Every page load is a real request: it is served by one of the app servers, recorded in RDS, and read back for display. Everything builds from an empty account with `terraform apply` and tears down with `terraform destroy`.

![Dashboard](docs/images/frontendDash-after-traffic.png)

## Architecture

```mermaid
flowchart TB
    internet([Internet]) --> igw["Internet Gateway"]
    igw --> alb["Application Load Balancer<br/>public subnets, 2 AZs<br/>listener on port 80"]
    alb -->|"HTTP 8080<br/>health check: /health"| asg
    subgraph asg["Auto Scaling Group: private app subnets, 2 AZs"]
        ec2a["EC2 + Flask/gunicorn, AZ a"]
        ec2b["EC2 + Flask/gunicorn, AZ b"]
    end
    asg -->|"MySQL 3306: write and read visits"| rds[("RDS MySQL<br/>private DB subnets, encrypted")]
    asg -.->|"GetSecretValue via IAM role"| sm["Secrets Manager<br/>DB credentials"]
    asg -.->|"outbound only: packages, AWS APIs"| nat["NAT Gateway<br/>public subnet"]
    nat -.-> igw
```

| Tier | Where it lives | What it does |
|---|---|---|
| Web | Public subnets in 2 AZs | Application Load Balancer receives internet traffic |
| App | Private subnets in 2 AZs | EC2 instances in an Auto Scaling Group run a Flask app behind gunicorn and record every request in the database |
| Data | Isolated private subnets in 2 AZs | RDS MySQL, reachable only from the app tier |

### Network layout

| Subnet | CIDR | Route to the internet |
|---|---|---|
| Public (x2) | 10.0.1.0/24, 10.0.2.0/24 | Internet Gateway (two-way) |
| Private app (x2) | 10.0.11.0/24, 10.0.12.0/24 | NAT Gateway (outbound only) |
| Private DB (x2) | 10.0.21.0/24, 10.0.22.0/24 | None |

![Network resource map](docs/images/vpc-resource-map.png)
![VPC resources](docs/images/vpc-resource.png)

## How a request flows

1. The browser reaches the load balancer on port 80 through the Internet Gateway.
2. The load balancer picks a healthy server in one of the two AZs and forwards the request to port 8080.
3. The server looks up its own instance ID and AZ, fetches the database login from Secrets Manager using its IAM role, and inserts a row into the `visits` table.
4. It reads the totals, per-AZ counts and latest requests back from the database and renders the dashboard.

Because the servers keep no state, any of them can handle any request, and a replaced server loses nothing. The state lives in the database.

## Design decisions

- **Security groups reference each other, not IP ranges.** The ALB group accepts port 80 from the internet, the app group accepts traffic only from the ALB group, and the database group accepts MySQL only from the app group. Auto Scaling changes instance IPs constantly, so IP-based rules would break.
- **No SSH and no key pairs.** Servers are reached through AWS Systems Manager Session Manager using an IAM role, so no inbound management port exists.
- **No password in the code, in state, or on disk.** RDS generates the master password (`manage_master_user_password`) and stores it in Secrets Manager. The app role can read that one secret and nothing else, and the app fetches it at runtime.
- **The app runs as a non-root user on port 8080.** Only root can bind port 80, so the target port is a variable. The load balancer still listens on 80.
- **A shallow health check.** The load balancer checks `/health`, which does not touch the database. If it checked the page that queries the database, a database problem would mark every server unhealthy and the Auto Scaling Group would start replacing healthy servers. Instead the page returns a 503 when the database is unreachable, and the servers stay in service.
- **IMDSv2 required** on all instances.
- **Rolling deployments.** Changing the launch template triggers an instance refresh that replaces servers one at a time, keeping at least 50% healthy, so the page keeps serving.
- **Remote state with locking.** State lives in a versioned S3 bucket, with a DynamoDB table preventing concurrent changes.
- **Five reusable modules** (`network`, `security`, `alb`, `compute`, `database`) wired together in the root `main.tf`, each taking inputs and exposing outputs.
- **App code lives in real files.** The startup script is a Terraform template (`templatefile`) that writes the app and page onto each server. It is compressed (`base64gzip`) to stay well under the 16 KB user-data limit.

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
    │   ├── user_data.sh.tftpl   # server startup script (template)
    │   └── app/                 # Flask app and dashboard page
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

   The build takes roughly 15 to 20 minutes. The database is the slow part, and the servers are created only after it exists, because the database address is part of their configuration. Allow a few more minutes after `apply` finishes for the servers to install their packages and pass health checks.

4. Open the address from `terraform output alb_dns_name` in a browser. Reload a few times: the serving instance and zone change while the request counter keeps climbing.
5. **Tear it down when you finish.** The NAT Gateway, load balancer and database bill by the hour:

   ```bash
   terraform destroy
   ```

**Preview the dashboard without AWS.** The app has a demo mode that shows fake numbers, which is handy for working on the page:

```bash
cd modules/compute/app
pip install flask
DEMO_MODE=1 python app.py      # on Windows cmd: set DEMO_MODE=1 and then python app.py
```

Then open http://127.0.0.1:5000.

## Verification

**The application.** Servers in both Availability Zones serve requests, and every request is stored in and read back from RDS.

![Dashboard after the first request](docs/images/frontend-app.png)
![Dashboard after more traffic](docs/images/frontendDash-after-traffic.png)

**Health checks.** The target group checks `/health`, and both servers are healthy.

![Target group health](docs/images/tg-new-health.png)

**Database.** Querying the `visits` table from an app server (credentials fetched from Secrets Manager with the instance role) shows rows grouped by server and zone, matching the totals on the dashboard.

![Visits table](docs/images/database-new.png)

**Auto Scaling.** During a rolling instance refresh, boot-time CPU on new servers pushed average CPU over the 50% target. The `AlarmHigh` alarm fired and target tracking scaled the group from 2 to 4 instances without any manual action.

![ASG instances in two AZs](docs/images/autoscale.png)
![Scale-out activity](docs/images/asg-activityHistory.png)
![Four instances](docs/images/asg-instance.png)
![CloudWatch alarm](docs/images/cloudWatchAlarm.png)
![CloudWatch alarm history](docs/images/AlarmCloudWatch.png)

*The dashboard, health check and database screenshots come from the final modular build with the database-backed app: 39 resources created from an empty state, both servers serving traffic from both AZs. The network, security group and Auto Scaling screenshots were taken from the first build, before the code was refactored into modules and the app was upgraded. The infrastructure they show is the same.*

## What I learned

- Boot-time CPU counted as load. My own scaling policy scaled out during a rolling refresh, so I added `estimated_instance_warmup` to make the autoscaler ignore new instances while they start.
- Terraform removes the default allow-all egress rule from security groups, so every tier that must make outbound calls needs an explicit rule.
- The autoscaler owns the instance count, so the ASG uses `ignore_changes` on `desired_capacity` to stop Terraform from resetting it.
- A health check should test whether a server is alive, not whether its dependencies are. Keeping `/health` separate from the database page stops a database problem from cascading into a fleet-wide replacement.
- The first bootstrap takes longer once the app installs packages at boot, so I raised the Auto Scaling health check grace period to 300 seconds. Otherwise a server could be replaced before it finished starting.
- Startup scripts written on Windows carry CRLF line endings that break bash on Linux, so the template strips carriage returns before encoding.
- Terraform treats `${...}` in a template as a placeholder, so the app code is passed in as a value with `file()` rather than pasted into the template.

## What I would change for production

- HTTPS on the load balancer with an ACM certificate, and an HTTP-to-HTTPS redirect.
- Build a machine image (EC2 Image Builder or Packer) with the app and its dependencies baked in, instead of installing packages at boot through the NAT Gateway, and pin the package versions.
- One NAT Gateway per AZ, so a single AZ failure doesn't cut off outbound access.
- `multi_az = true` on the database, `deletion_protection = true`, and a final snapshot on destroy.
- A current MySQL version (the database module takes an `engine_version` input; check which versions RDS currently offers in your region).
- Scoped-down IAM permissions for the deploying user, and OIDC or roles instead of long-lived access keys.
- The newer S3-native state locking (`use_lockfile`), which replaces the deprecated DynamoDB table.