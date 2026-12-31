# GilaniAI — Synthetic Staging Test Accounts

Never use real customer or learner accounts in staging or CI tests. Provision synthetic accounts in the isolated staging Supabase project:

| Role                | Synthetic Email Pattern               | Purpose                                                       |
| ------------------- | ------------------------------------- | ------------------------------------------------------------- |
| Student (Free)      | `staging-student-free@example.test`   | Onboarding, free-tier quotas, tutor, notes, quizzes, deletion |
| Student (Pro)       | `staging-student-pro@example.test`    | Pro entitlements, top-up wallet credits, AI billing           |
| Independent Teacher | `staging-teacher-indep@example.test`  | Independent teacher onboarding, assigned student escalations  |
| School Teacher      | `staging-teacher-school@example.test` | School-affiliated onboarding and scoped roster checks         |
| Admin               | `staging-admin@example.test`          | User/role admin, teacher approvals, AI pricing, audit logs    |

Store passwords/tokens exclusively in GitHub Environment Secrets (`staging`) and never commit them to Git.
