# Admin side
There are two admin surfaces:
1. **Admin console** (in the app, `/app/staff`): reviews, moderation, refunds, plans, users. It appears as **Admin console** in the sidebar only for accounts holding a platform role. The Overview tab shows what needs attention.
2. **Database admin** (`/django-admin/`): raw records, translation bundles, email delivery records. Needs `is_staff`.

Nobody is an admin by default. Register an account in the app, then on the server:
```
python manage.py make_admin you@example.com            # super_admin + database admin access
python manage.py make_admin mod@example.com --role marketplace_moderator
```
Sign out and in again. Roles are listed in `apps/access/catalog.py`.
