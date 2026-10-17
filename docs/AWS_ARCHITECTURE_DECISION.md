# Decision: should Clipify use AWS Elastic Beanstalk?

**Decision: no, not now.** It would add cost and moving parts without solving a problem we currently have. Revisit if one of the
triggers in §6 happens. Nothing was deployed or provisioned for this analysis.

Labels: **Verified** (read on the AWS pricing page, 2026-10-17), **From our repo**, **Not looked up**.

## 1. Current deployment (From our repo)
One EC2 instance (`m7i-flex.large`, 2 vCPU, 8 GiB, ap-south-1) running Docker Compose: `postgres`, `redis`, `minio`, `app` (FastAPI
under `uvicorn --reload`, source mounted from the host) and `worker` (Celery), behind host nginx with a Let's Encrypt certificate on a
`nip.io` name. State (database, Redis, MinIO media) lives in Docker volumes on that machine. Deploy = `rsync` the backend, build the
frontend and copy it to nginx; a worker restart is done by hand when no render is running. Stopped when not in use to avoid cost.

## 2. What Elastic Beanstalk is
A managed layer that creates and operates the resources for a web app (EC2 instances, load balancer, auto scaling, health checks,
logs, rolling deploys, rollback to an earlier application version). **Verified:** *Beanstalk itself has no additional charge*; you pay
for what it creates: EC2, Elastic Load Balancing (hourly + usage), a NAT gateway if instances are in private subnets, CloudWatch, and
any database or storage you add. **Verified:** new accounts get $100 in credits, up to $100 more for onboarding activities, valid with the
6-month free plan (the page estimates a minimal single-instance environment at about $12/month, which credits cover). Whether *our*
account has those credits is a question for the Billing console and was not checked.

## 3. The only plausible role
A stateless **web/API tier** on Beanstalk, with the Celery worker, Redis, Postgres and MinIO staying where they are or moving to managed
services. What it would solve: zero-downtime rolling deploys, automatic restart of an unhealthy API instance, one-click rollback,
horizontal scaling of the API.

## 4. Why it does not fit today
| Question | Answer |
|---|---|
| Specific problem solved? | None we have. There is one user at a time (a demo), deploys work (rsync + reload), and uptime is not a requirement |
| Which component would move? | `app` only. But the API reads and writes the same Postgres, Redis and MinIO as the worker, which sit in Docker volumes on the current instance |
| Secure connection to those | They would have to be exposed beyond the machine or moved: Postgres → RDS, Redis → ElastiCache, MinIO → S3, all in one VPC with security groups. That is three new services and a data migration to host one stateless process |
| Extra cost | load balancer + a second compute instance (the current one must keep the worker) + managed data services if moved; the exact hourly prices were **not looked up**. The $12/month estimate is for a *minimal single-instance* environment, not for this layout |
| Free tier / credits | possible for six months if the account is on the new plan (**unverified for our account**); afterwards billed. "Free credits" is not a reason to move |
| Deploy / config / logs / rollback | would improve (versioned releases, environment variables in the console, CloudWatch logs). Our current weak points can be fixed more cheaply (§5) |
| Risk | downtime during migration, secrets handling, two places to look when something breaks, duplicated environments to pay for, and the demo depends on both being healthy |
| Worker tier? | Beanstalk's worker environments are built around an SQS queue; ours uses Redis/Celery with long GPU-free renders, so they do not map cleanly |

## 5. Cheaper improvements that fix the real weaknesses
1. **Build images instead of live-mounting source.** Today a restart can lose packages installed by hand (edge-tts 7.3.1,
   youtube-transcript-api) and `--reload` is a development setting. Rebuild once; pin versions (already done in `requirements.txt`).
2. **A scripted deploy with a rollback.** One script that tags the Git commit, builds, restarts and keeps the previous tag.
3. **Disk and backups.** The server disk is 87 % full; add a cleanup of old render artifacts and a nightly `pg_dump` to S3.
4. **S3 instead of MinIO and RDS instead of the container database** only when data safety matters more than cost.
These deliver the benefits people usually want from Beanstalk (repeatable deploy, rollback) without a load balancer.

## 6. Reasons to revisit
More than one app instance needed for load; a requirement for zero-downtime releases; a second developer deploying often; a move of the
database and media to managed services anyway (then the API tier becomes a natural candidate). At that point compare Beanstalk with
simply running the same containers on ECS/Fargate or a second EC2 behind a load balancer.

## 7. For the presentation
"We evaluated Elastic Beanstalk and decided against it: its value is managing a stateless web tier, ours is a single stateful stack on
one machine, so adopting it would add a load balancer, data-service migration and cost without fixing a current problem. We listed
the cheaper fixes and the conditions that would change the decision."
