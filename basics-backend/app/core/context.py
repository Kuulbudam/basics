"""Who is making this request, and which tenant do they belong to.

THE TENANCY RULE (enforced here and in every service function):
  * A school user (student / instructor / admin) can only ever touch rows whose
    organization_id equals their own.
  * A rogue learner has no organization and can only touch rows they own.
  * Nobody can reach another school's rows by guessing ids: every lookup
    filters by tenant in the same SQL statement as the id."""

from dataclasses import dataclass

from app.core.errors import forbidden


@dataclass(frozen=True)
class Ctx:
    user_id: str
    org_id: str | None        # None for rogue learners
    role: str                 # student | instructor | admin | rogue
    name: str
    email: str
    must_change_password: bool = False

    @property
    def is_rogue(self) -> bool:
        return self.role == "rogue"

    @property
    def is_staff(self) -> bool:
        return self.role in ("instructor", "admin")


def require_school(ctx: Ctx) -> str:
    """Return the organization id, or refuse rogue learners."""
    if ctx.org_id is None:
        raise forbidden("This is only available to school accounts.")
    return ctx.org_id


def require_role(ctx: Ctx, *roles: str) -> None:
    if ctx.role not in roles:
        raise forbidden("Your account type cannot do that.")


def tenant_where(ctx: Ctx, alias: str = "") -> tuple[str, list]:
    """SQL fragment limiting rows (that have organization_id and owner_id) to
    the caller's tenant. School users see their whole school; a rogue learner
    only sees their own rows."""
    prefix = f"{alias}." if alias else ""

    if ctx.org_id is not None:
        return f"{prefix}organization_id = ?", [ctx.org_id]

    return f"{prefix}organization_id IS NULL AND {prefix}owner_id = ?", [ctx.user_id]
