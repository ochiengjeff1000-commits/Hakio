from django.db import transaction

from apps.access.services import grant_role

from .models import Organization, OrganizationMember, OrganizationRole, VerificationStatus


def system_role(slug) -> OrganizationRole:
    return OrganizationRole.objects.get(slug=slug, organization=None)


def get_membership(user, org_id):
    return (OrganizationMember.objects.select_related("role", "organization")
            .filter(user=user, organization_id=org_id, status=OrganizationMember.Status.ACTIVE).first())


def member_can(member, perm: str) -> bool:
    return bool(member and perm in member.role.permissions)


@transaction.atomic
def create_organization(creator, data, job_title) -> Organization:
    org = Organization.objects.create(created_by=creator, **data)
    OrganizationMember.objects.create(organization=org, user=creator, role=system_role("owner"),
                                      job_title=job_title, status=OrganizationMember.Status.ACTIVE)
    return org
