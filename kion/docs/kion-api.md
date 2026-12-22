# Kion API

Last updated: 2026-12-22

How to query and drive Kion's API for ARL. Found 2026-12-03 while attaching the Azure platform subscriptions (KION-09). Everything here was run against the live instance unless it says "untested."

## Access

| Item | Value |
|---|---|
| Base URL | `https://kion.arl.psu.edu/api`. Calls without `/api` return the web UI HTML with a 200, which is not JSON (found 2026-12-06). Paths below such as `/v3/account` sit under it |
| Auth | `Authorization: Bearer <key>`. The key is a Kion App API key. John keeps it in the `KION_API_KEY` environment variable |
| Version | Kion 3.17.6 |
| Swagger UI | `https://kion.arl.psu.edu/swagger/` |
| Swagger spec | `https://kion.arl.psu.edu/swagger/swagger.json` (about 2.5 MB, 471 paths, same Bearer key). Download it to its own temp folder and parse it with `python -I`, not into the repo |
| Existing client | The PowerShell module in `C:\Users\jbt8\source\repos\jbtyndall\arl-cloud-provisioning` (`Private/Kion`). It wraps the same calls: `Connect-Kion`, `Invoke-KionApiRequest`, and `Get-KionProject` |

Rules:

- Use GET calls unless John approves a write. Say what a write will do before sending it.
- Never print or log the key. Pass it from the environment variable in the header.
- Responses are wrapped: most return `{ "status": 200, "data": ... }`. A few v4 and search calls nest the list under `data.items`.
- A 404 with `{"status":404}` or a non-JSON "Method Not Allowed" usually means the wrong path or version, not a missing object.

## IDs that are easy to confuse

| Thing | ID | Notes |
|---|---|---|
| AWS billing source ("ARL Master Payer") | 1 | `payer_id` 1 on every AWS account |
| Azure billing source ("Azure EA") | 3 | The v3 `/payer/{id}/...` endpoints take this one |
| Azure payer object | 2 | Returned inside `azure_payer` by `GET /v4/billing-source`. `/v3/payer/2/...` answers "payer not found" |
| Account type, Azure EA Government | 7 | Use this for every Azure subscription. `GET /v3/account/type` lists all types |
| Project "ITS Organization Management" | 5 | Holds the AWS payer, GovCloud management, log archive, and Kion accounts, and the Azure platform subscriptions |
| Project "ITS Shared Services" | 6 | `ARL-ITS` and `ARL-ITS-Sandbox` |
| OU of both | 7 | |

## Read-only calls that work

| Call | Returns |
|---|---|
| `GET /v3/account` | Accounts attached to projects, with `project_id` and `payer_id` |
| `GET /v3/account-cache` | Accounts Kion knows but has not attached to a project |
| `GET /v3/account/{id}` | One account, including `start_datecode` and `skip_access_checking` |
| `GET /v3/account-cache/{id}/status` | `true` when Kion can reach the account |
| `GET /v3/payer/3/unlinked-accounts` | Azure subscriptions in the billing data that Kion has not linked yet |
| `GET /v4/billing-source` | The billing sources and their payer objects. There is no v3 list. `GET /v3/billing-source` answers "Method Not Allowed" |
| `GET /v3/project/{id}`, `/accounts`, `/cloud-rule`, `/cloud-access-role`, `/project-cloud-access-role`, `/permission-mapping`, `/enforcement` | Project settings |
| `GET /v3/project/{id}/budget` | 400 "budgets not available in spend plan mode" for project 5, which is in spend plan mode |

## Writes used so far

| Call | Effect | Undo |
|---|---|---|
| `POST /v3/payer/3/link-account` with `account_number` (the subscription ID), `account_name`, and `account_type_id` 7 | Adds an Azure subscription to the cache. Changes nothing in Azure | `DELETE /v3/account-cache/{id}` (untested) |
| `POST /v3/account-cache/{id}/convert/{project_id}?start_datecode=202612` | Attaches a cached account to a project. `start_datecode` is `YYYYMM` and is required. Kion then applies the project's cloud rules and access roles. Returns the new account ID as `record_id` | `DELETE /v3/account/revert/{id}` (untested) |
| `DELETE /v3/project-cloud-access-role/{id}` | Deletes a project CAR. Kion removes its IAM role from the AWS accounts. Used 2026-12-06 on CAR 10 | Recreate the CAR with the same settings |
| `POST /v3/project-cloud-access-role` with `name`, `project_id`, `aws_iam_role_name`, `account_ids`, `aws_iam_policies` (policy IDs), `user_group_ids`, and the access flags | Creates a project CAR. Returns `record_id`. Used 2026-12-06 for CAR 64 | `DELETE` it |
| `POST /v3/temporary-credentials/cloud-access-role` with `account_number` and `cloud_access_role_name` (`GlobalAdmin`) | Generates a STAK. Returns `access_key`, `secret_access_key`, and `session_token` under `data`. Used 2026-12-11 for ARL-ITS (890884507059), and 2026-12-22 for ARLPSU (117021256943, `CT-GlobalAdmin`) to attach an SCP, because only the management account can attach SCPs. For a single command, keep the three values in environment variables and unset `AWS_PROFILE`. Do not write them to a file. Creates nothing in AWS beyond the session | None needed. It expires |
| `DELETE /v3/account/{id}` | Removes an account from Kion. Returned 200 on 2026-12-19 for ARL-CINO-VERDE (ID 55, a closed GovCloud account the Kion alert called inaccessible). Afterward `GET /v3/account/55` returns 404 and the account is gone from `GET /v3/account`. Changes nothing in AWS | None needed for a closed account. `DELETE /v3/account/revert/{id}` (untested) moves a live account back to the cache instead |

`GET /v3/me/cloud-access-role` lists the roles and accounts the key can generate credentials for. GlobalAdmin is there for every account under the OU. The project-level CAR lists do not show it because it is attached at the OU.

`PATCH /v3/project-cloud-access-role/{id}` cannot change `aws_iam_role_name`. It is set at creation, so changing it means delete and recreate (2026-12-06, from the swagger).

The swagger descriptions for `link-account` say "AWS account number". It works with an Azure subscription ID.

`POST /v3/account-cache?account-type=azure` also imports an Azure subscription, but it wants a `payer_id` that is ambiguous between 2 and 3. Use `link-account` instead.

## What Kion needs in Azure

Tested 2026-12-03: Reader for Kion's service principal at `mg-platform` is enough to link a subscription to the cache, pass the access check, and attach it to a project. Owner is only needed on `mg-projects`, where Kion creates subscriptions. The Reader grant is in `azure/terraform/kion.tf` (`kion_platform_reader`). Attaching to project 5 changed nothing in Azure, because project 5 has no cloud rules and its only cloud access role (`BillingAdmin`) is AWS-only. See KION-09 in `azure/docs/build-checklist.md`.

## Identity systems, users, and groups (read-only, checked 2026-12-19)

| Call | Returns |
|---|---|
| `GET /v3/idms` | Identity systems: ID 1 Internal Directory, ID 2 ARL WebAuth (Okta), ID 3 ARL Single Sign-On. Project user groups use ID 3 |
| `GET /v3/user` | All users. People can appear twice, once per identity system. Gary Stump is user 95 (Okta) and user 237 (ARL Single Sign-On). Use the ARL Single Sign-On one |
| `GET /v3/user-group` | All user groups |
| `GET /v3/user-group/{id}` | The group and its members under `data.users`. `GET /v3/user-group/{id}/users` returns 404 |
| `GET /v3/project/{id}/permission-mapping` | Which users and groups hold which app role on the project. Only rows with `user_ids` or `user_groups_ids` filled in matter |
| `GET /v3/account/by-account-number/{number}` | One account by AWS account number. Returns 404 "account not found" when Kion has no such account |

`GET /v3/account` returned 34 attached accounts on 2026-12-19, before ARL-CINO-VERDE was deleted. It does not list closed accounts that were never attached or were already removed.

A project in the Archive OU (OU 12) can still show `archived: false` on `GET /v3/project/{id}`. Check `ou_id` as well. A user group can show `enabled: false` and still list members.

## Not found yet

- An endpoint that lists Azure subscriptions Kion cannot see because of missing access.
- Whether `revert` and cache `DELETE` leave anything behind. Test them on a throwaway subscription before relying on them.
