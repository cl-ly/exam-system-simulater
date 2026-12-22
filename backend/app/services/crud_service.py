from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Candidate, Plan, Qualification, QuotaAllocation, School, Volunteer
from app.models.base import utcnow
from app.schemas.candidate import CandidateCreate, CandidateOut, CandidateUpdate
from app.schemas.common import PaginatedResponse
from app.schemas.plan import (
    BATCH_CATEGORY_MAP,
    PlanBatchControlLine,
    PlanBatchControlLineOut,
    PlanCreate,
    PlanOut,
    PlanUpdate,
    QuotaAllocationCreate,
    QuotaAllocationOut,
    QuotaAllocationUpdate,
)
from app.schemas.qualification import QualificationCreate, QualificationOut, QualificationUpdate
from app.schemas.school import SchoolCreate, SchoolOut, SchoolUpdate
from app.schemas.volunteer import (
    BATCH_VOLUNTEER_LIMIT,
    VolunteerBatchReplace,
    VolunteerCreate,
    VolunteerOut,
    VolunteerUpdate,
)
from app.services.exceptions import ConflictError, DomainValidationError, NotFoundError


def _commit_or_conflict(db: Session, message: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(message) from exc


# ---------- School ----------


def list_schools(
    db: Session,
    *,
    school_type: str | None = None,
    unified_batch: int | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[SchoolOut]:
    stmt = select(School)
    count_stmt = select(func.count(School.id))

    if school_type:
        stmt = stmt.where(School.school_type == school_type)
        count_stmt = count_stmt.where(School.school_type == school_type)
    if unified_batch is not None:
        stmt = stmt.where(School.unified_batch == unified_batch)
        count_stmt = count_stmt.where(School.unified_batch == unified_batch)
    if keyword:
        pattern = f"%{keyword.strip()}%"
        cond = or_(School.code.ilike(pattern), School.name.ilike(pattern))
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(stmt.order_by(School.id).offset((page - 1) * page_size).limit(page_size)).all()
    return PaginatedResponse[SchoolOut](
        items=[SchoolOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_school(db: Session, school_id: int) -> SchoolOut:
    obj = db.get(School, school_id)
    if obj is None:
        raise NotFoundError(f"学校 {school_id} 不存在")
    return SchoolOut.model_validate(obj)


def create_school(db: Session, data: SchoolCreate) -> SchoolOut:
    obj = School(**data.model_dump())
    db.add(obj)
    _commit_or_conflict(db, f"学校编号 {data.code} 已存在或约束冲突")
    db.refresh(obj)
    return SchoolOut.model_validate(obj)


def update_school(db: Session, school_id: int, data: SchoolUpdate) -> SchoolOut:
    obj = db.get(School, school_id)
    if obj is None:
        raise NotFoundError(f"学校 {school_id} 不存在")
    updates = data.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(obj, k, v)
    if obj.school_type == "JUNIOR" and any(updates.get(k) is not None for k in ("unified_batch", "high_school_tier")):
        raise DomainValidationError("初中不允许设置高中批次或类别")
    if obj.school_type == "HIGH":
        if obj.unified_batch not in (3, 4):
            raise DomainValidationError("高中必须设置 unified_batch 为 3 或 4")
    else:
        obj.unified_batch = None
        obj.high_school_tier = None
    _commit_or_conflict(db, "更新学校失败：编号冲突或约束违规")
    db.refresh(obj)
    return SchoolOut.model_validate(obj)


def delete_school(db: Session, school_id: int) -> None:
    obj = db.get(School, school_id)
    if obj is None:
        raise NotFoundError(f"学校 {school_id} 不存在")
    db.delete(obj)
    _commit_or_conflict(db, f"学校 {school_id} 已被考生、计划或历史运行引用，无法删除")


# ---------- Candidate ----------


def _to_candidate_out(db: Session, obj: Candidate, school_names: dict[int, str] | None = None) -> CandidateOut:
    if school_names is not None:
        junior_name = school_names.get(obj.junior_id)
    else:
        junior = db.get(School, obj.junior_id)
        junior_name = junior.name if junior else None
    out = CandidateOut.model_validate(obj)
    out.junior_name = junior_name
    return out


def list_candidates(
    db: Session,
    *,
    year: int | None = None,
    junior_id: int | None = None,
    min_score: int | None = None,
    max_score: int | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[CandidateOut]:
    stmt = select(Candidate)
    count_stmt = select(func.count(Candidate.id))

    if year is not None:
        stmt = stmt.where(Candidate.year == year)
        count_stmt = count_stmt.where(Candidate.year == year)
    if junior_id is not None:
        stmt = stmt.where(Candidate.junior_id == junior_id)
        count_stmt = count_stmt.where(Candidate.junior_id == junior_id)
    if min_score is not None:
        stmt = stmt.where(Candidate.total_score >= min_score)
        count_stmt = count_stmt.where(Candidate.total_score >= min_score)
    if max_score is not None:
        stmt = stmt.where(Candidate.total_score <= max_score)
        count_stmt = count_stmt.where(Candidate.total_score <= max_score)
    if keyword:
        pattern = f"%{keyword.strip()}%"
        cond = or_(Candidate.exam_no.ilike(pattern), Candidate.name.ilike(pattern))
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(Candidate.total_score.desc(), Candidate.tie_rank.asc(), Candidate.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    junior_ids = {r.junior_id for r in rows}
    school_names = (
        dict(db.execute(select(School.id, School.name).where(School.id.in_(junior_ids))).all())
        if junior_ids
        else {}
    )
    return PaginatedResponse[CandidateOut](
        items=[_to_candidate_out(db, r, school_names) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_candidate(db: Session, candidate_id: int) -> CandidateOut:
    obj = db.get(Candidate, candidate_id)
    if obj is None:
        raise NotFoundError(f"考生 {candidate_id} 不存在")
    return _to_candidate_out(db, obj)


def create_candidate(db: Session, data: CandidateCreate, settings: Settings) -> CandidateOut:
    if data.total_score > settings.max_total_score:
        raise DomainValidationError(f"总分 {data.total_score} 超过上限 {settings.max_total_score}")
    junior = db.get(School, data.junior_id)
    if junior is None or junior.school_type != "JUNIOR":
        raise DomainValidationError(f"所属初中 {data.junior_id} 不存在或非初中")
    obj = Candidate(**data.model_dump())
    db.add(obj)
    _commit_or_conflict(db, "创建考生失败：考生编号或同分序号重复")
    db.refresh(obj)
    return _to_candidate_out(db, obj, {junior.id: junior.name})


def update_candidate(db: Session, candidate_id: int, data: CandidateUpdate, settings: Settings) -> CandidateOut:
    obj = db.get(Candidate, candidate_id)
    if obj is None:
        raise NotFoundError(f"考生 {candidate_id} 不存在")
    updates = data.model_dump(exclude_unset=True)
    if "total_score" in updates and updates["total_score"] > settings.max_total_score:
        raise DomainValidationError(f"总分 {updates['total_score']} 超过上限 {settings.max_total_score}")
    if "junior_id" in updates:
        junior = db.get(School, updates["junior_id"])
        if junior is None or junior.school_type != "JUNIOR":
            raise DomainValidationError(f"所属初中 {updates['junior_id']} 不存在或非初中")
    for k, v in updates.items():
        setattr(obj, k, v)
    _commit_or_conflict(db, "更新考生失败：考生编号或同分序号重复")
    db.refresh(obj)
    return _to_candidate_out(db, obj)


def delete_candidate(db: Session, candidate_id: int) -> None:
    obj = db.get(Candidate, candidate_id)
    if obj is None:
        raise NotFoundError(f"考生 {candidate_id} 不存在")
    db.delete(obj)
    _commit_or_conflict(db, f"考生 {candidate_id} 已被历史运行引用，无法删除")


# ---------- Plan ----------


def _to_plan_out(
    db: Session,
    obj: Plan,
    schools: dict[int, School] | None = None,
    alloc_sums: dict[int, int] | None = None,
) -> PlanOut:
    school = schools.get(obj.school_id) if schools is not None else db.get(School, obj.school_id)
    out = PlanOut.model_validate(obj)
    if school:
        out.school_code = school.code
        out.school_name = school.name
    if obj.batch == 2:
        if alloc_sums is not None:
            out.allocated_quota_sum = alloc_sums.get(obj.id, 0)
        else:
            out.allocated_quota_sum = (
                db.scalar(
                    select(func.coalesce(func.sum(QuotaAllocation.initial_quota), 0)).where(
                        QuotaAllocation.plan_id == obj.id
                    )
                )
                or 0
            )
    return out


def list_plans(
    db: Session,
    *,
    year: int | None = None,
    school_id: int | None = None,
    batch: int | None = None,
    category: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[PlanOut]:
    stmt = select(Plan)
    count_stmt = select(func.count(Plan.id))

    if year is not None:
        stmt = stmt.where(Plan.year == year)
        count_stmt = count_stmt.where(Plan.year == year)
    if school_id is not None:
        stmt = stmt.where(Plan.school_id == school_id)
        count_stmt = count_stmt.where(Plan.school_id == school_id)
    if batch is not None:
        stmt = stmt.where(Plan.batch == batch)
        count_stmt = count_stmt.where(Plan.batch == batch)
    if category is not None:
        stmt = stmt.where(Plan.category == category)
        count_stmt = count_stmt.where(Plan.category == category)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(Plan.batch, Plan.school_id, Plan.id).offset((page - 1) * page_size).limit(page_size)
    ).all()

    school_ids = {r.school_id for r in rows}
    schools = (
        {s.id: s for s in db.scalars(select(School).where(School.id.in_(school_ids))).all()}
        if school_ids
        else {}
    )
    b2_ids = [r.id for r in rows if r.batch == 2]
    alloc_sums = (
        dict(
            db.execute(
                select(QuotaAllocation.plan_id, func.coalesce(func.sum(QuotaAllocation.initial_quota), 0))
                .where(QuotaAllocation.plan_id.in_(b2_ids))
                .group_by(QuotaAllocation.plan_id)
            ).all()
        )
        if b2_ids
        else {}
    )

    return PaginatedResponse[PlanOut](
        items=[_to_plan_out(db, r, schools, alloc_sums) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_plan(db: Session, plan_id: int) -> PlanOut:
    obj = db.get(Plan, plan_id)
    if obj is None:
        raise NotFoundError(f"招生计划 {plan_id} 不存在")
    return _to_plan_out(db, obj)


def create_plan(db: Session, data: PlanCreate, settings: Settings) -> PlanOut:
    school = db.get(School, data.school_id)
    if school is None or school.school_type != "HIGH":
        raise DomainValidationError(f"学校 {data.school_id} 不存在或非高中")
    if school.unified_batch == 4 and data.batch in (1, 2, 3):
        raise DomainValidationError("第四批高中不允许设置第一、二、三批计划")
    if school.unified_batch == 3 and data.batch == 4:
        raise DomainValidationError("第三批高中不允许设置第四批计划")
    if data.control_line is not None and data.control_line > settings.max_total_score:
        raise DomainValidationError(f"计划控制线超过总分上限 {settings.max_total_score}")

    obj = Plan(**data.model_dump())
    db.add(obj)
    _commit_or_conflict(db, f"学校 {data.school_id} 在 {data.year} 年第 {data.batch} 批已有招生计划")
    db.refresh(obj)
    return _to_plan_out(db, obj, {school.id: school})


def update_plan(db: Session, plan_id: int, data: PlanUpdate, settings: Settings) -> PlanOut:
    obj = db.get(Plan, plan_id)
    if obj is None:
        raise NotFoundError(f"招生计划 {plan_id} 不存在")
    updates = data.model_dump(exclude_unset=True)
    batch = updates.get("batch", obj.batch)
    school_id = updates.get("school_id", obj.school_id)
    expected = BATCH_CATEGORY_MAP[batch]
    if updates.get("category", expected) != expected:
        raise DomainValidationError("计划类别与批次不一致")
    updates["category"] = expected
    if (school_id, batch) != (obj.school_id, obj.batch):
        school = db.get(School, school_id)
        if school is None or school.school_type != "HIGH" or school.unified_batch != (4 if batch == 4 else 3):
            raise DomainValidationError("目标高中与计划批次不匹配")
        if batch == 1 and school.self_recruit_flag is False:
            raise DomainValidationError("目标高中未启用自主招生")
        if db.scalar(select(QuotaAllocation.id).where(QuotaAllocation.plan_id == obj.id).limit(1)):
            raise DomainValidationError("已有名额分配，不能更改计划所属高中或批次")
        if db.scalar(select(Volunteer.id).where(Volunteer.year == obj.year,
                Volunteer.target_school_id == obj.school_id, Volunteer.batch == obj.batch).limit(1)):
            raise DomainValidationError("原计划已有考生填报，请先调整志愿")
        if obj.batch == 1 and db.scalar(select(Qualification.id).where(
                Qualification.year == obj.year, Qualification.school_id == obj.school_id).limit(1)):
            raise DomainValidationError("原计划已有自招资格，请先调整资格")
        if obj.batch == 3 and db.scalar(select(Plan.id).where(Plan.year == obj.year,
                Plan.school_id == obj.school_id, Plan.batch.in_([1, 2])).limit(1)):
            raise DomainValidationError("原第三批计划仍需接收第一、二批结转")
    if "control_line" in updates and updates["control_line"] is not None:
        if updates["control_line"] > settings.max_total_score:
            raise DomainValidationError(f"计划控制线超过总分上限 {settings.max_total_score}")
    if "initial_quota" in updates and obj.batch == 2:
        allocated = (
            db.scalar(
                select(func.coalesce(func.sum(QuotaAllocation.initial_quota), 0)).where(
                    QuotaAllocation.plan_id == obj.id
                )
            )
            or 0
        )
        if updates["initial_quota"] < allocated:
            raise DomainValidationError(f"名额分配总池 ({updates['initial_quota']}) 小于已分配给各初中之和 ({allocated})")
    for k, v in updates.items():
        setattr(obj, k, v)
    _commit_or_conflict(db, "更新招生计划失败")
    db.refresh(obj)
    return _to_plan_out(db, obj)


def delete_plan(db: Session, plan_id: int) -> None:
    obj = db.get(Plan, plan_id)
    if obj is None:
        raise NotFoundError(f"招生计划 {plan_id} 不存在")
    db.delete(obj)
    _commit_or_conflict(db, f"招生计划 {plan_id} 已被历史运行引用，无法删除")


def batch_update_plan_control_line(
    db: Session, data: PlanBatchControlLine, settings: Settings
) -> PlanBatchControlLineOut:
    if data.control_line > settings.max_total_score:
        raise DomainValidationError(f"计划控制线超过总分上限 {settings.max_total_score}")

    conds = [Plan.year == data.year]
    if data.batch is not None:
        conds.append(Plan.batch == data.batch)
    if data.mode == "RAISE_ONLY":
        conds.extend([Plan.control_line.is_not(None), Plan.control_line < data.control_line])
    else:
        conds.append(or_(Plan.control_line.is_(None), Plan.control_line != data.control_line))

    res = db.execute(
        update(Plan).where(*conds).values(control_line=data.control_line, updated_at=utcnow())
    )
    _commit_or_conflict(db, "批量更新计划控制线失败")
    return PlanBatchControlLineOut(
        updated=int(res.rowcount or 0),
        control_line=data.control_line,
        batch=data.batch,
        mode=data.mode,
    )


# ---------- QuotaAllocation ----------


def _to_quota_out(db: Session, obj: QuotaAllocation, school_names: dict[int, str] | None = None) -> QuotaAllocationOut:
    out = QuotaAllocationOut.model_validate(obj)
    if school_names is not None:
        out.school_name = school_names.get(obj.school_id)
        out.junior_name = school_names.get(obj.junior_id)
    else:
        hs = db.get(School, obj.school_id)
        js = db.get(School, obj.junior_id)
        out.school_name = hs.name if hs else None
        out.junior_name = js.name if js else None
    return out


def list_quota_allocations(
    db: Session,
    *,
    year: int | None = None,
    plan_id: int | None = None,
    school_id: int | None = None,
    junior_id: int | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[QuotaAllocationOut]:
    stmt = select(QuotaAllocation)
    count_stmt = select(func.count(QuotaAllocation.id))

    if year is not None:
        stmt = stmt.join(Plan, QuotaAllocation.plan_id == Plan.id).where(Plan.year == year)
        count_stmt = count_stmt.join(Plan, QuotaAllocation.plan_id == Plan.id).where(Plan.year == year)
    if plan_id is not None:
        stmt = stmt.where(QuotaAllocation.plan_id == plan_id)
        count_stmt = count_stmt.where(QuotaAllocation.plan_id == plan_id)
    if school_id is not None:
        stmt = stmt.where(QuotaAllocation.school_id == school_id)
        count_stmt = count_stmt.where(QuotaAllocation.school_id == school_id)
    if junior_id is not None:
        stmt = stmt.where(QuotaAllocation.junior_id == junior_id)
        count_stmt = count_stmt.where(QuotaAllocation.junior_id == junior_id)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(QuotaAllocation.plan_id, QuotaAllocation.junior_id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    sids = {r.school_id for r in rows} | {r.junior_id for r in rows}
    school_names = (
        dict(db.execute(select(School.id, School.name).where(School.id.in_(sids))).all()) if sids else {}
    )
    return PaginatedResponse[QuotaAllocationOut](
        items=[_to_quota_out(db, r, school_names) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_quota_allocation(db: Session, allocation_id: int) -> QuotaAllocationOut:
    obj = db.get(QuotaAllocation, allocation_id)
    if obj is None:
        raise NotFoundError(f"名额分配记录 {allocation_id} 不存在")
    return _to_quota_out(db, obj)


def create_quota_allocation(db: Session, data: QuotaAllocationCreate) -> QuotaAllocationOut:
    plan = db.get(Plan, data.plan_id)
    if plan is None:
        raise DomainValidationError(f"计划 {data.plan_id} 不存在")
    if plan.batch != 2:
        raise DomainValidationError("名额分配仅允许关联第二批计划")
    junior = db.get(School, data.junior_id)
    if junior is None or junior.school_type != "JUNIOR":
        raise DomainValidationError(f"初中 {data.junior_id} 不存在或非初中")

    current_sum = (
        db.scalar(
            select(func.coalesce(func.sum(QuotaAllocation.initial_quota), 0)).where(
                QuotaAllocation.plan_id == plan.id
            )
        )
        or 0
    )
    if current_sum + data.initial_quota > plan.initial_quota:
        raise DomainValidationError(
            f"分配后初中名额之和 ({current_sum + data.initial_quota}) 超过第二批总池容 ({plan.initial_quota})"
        )

    obj = QuotaAllocation(
        plan_id=plan.id,
        school_id=plan.school_id,
        junior_id=data.junior_id,
        initial_quota=data.initial_quota,
    )
    db.add(obj)
    _commit_or_conflict(db, f"计划 {plan.id} 已存在针对初中 {data.junior_id} 的名额分配")
    db.refresh(obj)
    return _to_quota_out(db, obj)


def update_quota_allocation(
    db: Session, allocation_id: int, data: QuotaAllocationUpdate
) -> QuotaAllocationOut:
    obj = db.get(QuotaAllocation, allocation_id)
    if obj is None:
        raise NotFoundError(f"名额分配记录 {allocation_id} 不存在")
    plan = db.get(Plan, data.plan_id or obj.plan_id)
    if plan is None or plan.batch != 2 or plan.year != obj.plan.year:
        raise DomainValidationError("名额分配须关联同年度第二批计划")
    if data.school_id is not None and data.school_id != plan.school_id:
        raise DomainValidationError("高中与目标计划不一致")
    junior = db.get(School, data.junior_id or obj.junior_id)
    if junior is None or junior.school_type != "JUNIOR":
        raise DomainValidationError("名额分配的初中无效")
    quota = data.initial_quota if data.initial_quota is not None else obj.initial_quota
    other_sum = db.scalar(select(func.sum(QuotaAllocation.initial_quota)).where(
        QuotaAllocation.plan_id == plan.id, QuotaAllocation.id != obj.id)) or 0
    if other_sum + quota > plan.initial_quota:
        raise DomainValidationError(f"更新后初中名额之和 ({other_sum + quota}) 超过第二批总池容 ({plan.initial_quota})")
    obj.plan_id, obj.school_id, obj.junior_id = plan.id, plan.school_id, junior.id
    obj.initial_quota = quota
    _commit_or_conflict(db, "更新名额分配失败")
    db.refresh(obj)
    return _to_quota_out(db, obj)


def delete_quota_allocation(db: Session, allocation_id: int) -> None:
    obj = db.get(QuotaAllocation, allocation_id)
    if obj is None:
        raise NotFoundError(f"名额分配记录 {allocation_id} 不存在")
    db.delete(obj)
    _commit_or_conflict(db, f"名额分配记录 {allocation_id} 已被历史运行引用，无法删除")


# ---------- Qualification ----------


def _to_qualification_out(
    db: Session,
    obj: Qualification,
    candidates: dict[int, Candidate] | None = None,
    school_names: dict[int, str] | None = None,
) -> QualificationOut:
    out = QualificationOut.model_validate(obj)
    cand = candidates.get(obj.candidate_id) if candidates is not None else db.get(Candidate, obj.candidate_id)
    if cand:
        out.candidate_exam_no = cand.exam_no
        out.candidate_name = cand.name
    if school_names is not None:
        out.school_name = school_names.get(obj.school_id)
    else:
        school = db.get(School, obj.school_id)
        out.school_name = school.name if school else None
    return out


def list_qualifications(
    db: Session,
    *,
    year: int | None = None,
    school_id: int | None = None,
    candidate_id: int | None = None,
    qualified: bool | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[QualificationOut]:
    stmt = select(Qualification)
    count_stmt = select(func.count(Qualification.id))

    if year is not None:
        stmt = stmt.where(Qualification.year == year)
        count_stmt = count_stmt.where(Qualification.year == year)
    if school_id is not None:
        stmt = stmt.where(Qualification.school_id == school_id)
        count_stmt = count_stmt.where(Qualification.school_id == school_id)
    if candidate_id is not None:
        stmt = stmt.where(Qualification.candidate_id == candidate_id)
        count_stmt = count_stmt.where(Qualification.candidate_id == candidate_id)
    if qualified is not None:
        stmt = stmt.where(Qualification.qualified == qualified)
        count_stmt = count_stmt.where(Qualification.qualified == qualified)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(Qualification.school_id, Qualification.assess_rank, Qualification.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    cids = {r.candidate_id for r in rows}
    sids = {r.school_id for r in rows}
    candidates = (
        {c.id: c for c in db.scalars(select(Candidate).where(Candidate.id.in_(cids))).all()} if cids else {}
    )
    school_names = (
        dict(db.execute(select(School.id, School.name).where(School.id.in_(sids))).all()) if sids else {}
    )
    return PaginatedResponse[QualificationOut](
        items=[_to_qualification_out(db, r, candidates, school_names) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_qualification(db: Session, qualification_id: int) -> QualificationOut:
    obj = db.get(Qualification, qualification_id)
    if obj is None:
        raise NotFoundError(f"自主招生资格记录 {qualification_id} 不存在")
    return _to_qualification_out(db, obj)


def create_qualification(db: Session, data: QualificationCreate) -> QualificationOut:
    cand = db.get(Candidate, data.candidate_id)
    if cand is None or cand.year != data.year:
        raise DomainValidationError(f"考生 {data.candidate_id} 在 {data.year} 年度不存在")
    school = db.get(School, data.school_id)
    if school is None or school.school_type != "HIGH" or school.unified_batch != 3:
        raise DomainValidationError(f"学校 {data.school_id} 不具备第一批自主招生资格")

    obj = Qualification(**data.model_dump())
    db.add(obj)
    _commit_or_conflict(db, "创建自招资格失败：考生资格或校内考核排名重复")
    db.refresh(obj)
    return _to_qualification_out(db, obj, {cand.id: cand}, {school.id: school.name})


def update_qualification(
    db: Session, qualification_id: int, data: QualificationUpdate
) -> QualificationOut:
    obj = db.get(Qualification, qualification_id)
    if obj is None:
        raise NotFoundError(f"自主招生资格记录 {qualification_id} 不存在")
    updates = data.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(obj, k, v)
    candidate = db.get(Candidate, obj.candidate_id)
    if candidate is None or candidate.year != obj.year:
        raise DomainValidationError("自招资格须关联同年度考生")
    school = db.get(School, obj.school_id)
    if (school is None or school.unified_batch != 3 or school.self_recruit_flag is False
            or not db.scalar(select(Plan.id).where(Plan.school_id == obj.school_id,
                                                  Plan.year == obj.year, Plan.batch == 1))):
        raise DomainValidationError("目标学校没有可用的第一批自招计划")
    if obj.qualified and obj.assess_rank is None:
        raise DomainValidationError("通过自主招生资格时必须提供 assess_rank")
    _commit_or_conflict(db, "更新自招资格失败：校内考核排名重复")
    db.refresh(obj)
    return _to_qualification_out(db, obj)


def delete_qualification(db: Session, qualification_id: int) -> None:
    obj = db.get(Qualification, qualification_id)
    if obj is None:
        raise NotFoundError(f"自主招生资格记录 {qualification_id} 不存在")
    db.delete(obj)
    _commit_or_conflict(db, "删除自招资格失败")


# ---------- Volunteer ----------


def _to_volunteer_out(
    db: Session,
    obj: Volunteer,
    candidates: dict[int, Candidate] | None = None,
    schools: dict[int, School] | None = None,
) -> VolunteerOut:
    out = VolunteerOut.model_validate(obj)
    cand = candidates.get(obj.candidate_id) if candidates is not None else db.get(Candidate, obj.candidate_id)
    if cand:
        out.candidate_exam_no = cand.exam_no
        out.candidate_name = cand.name
    school = schools.get(obj.target_school_id) if schools is not None else db.get(School, obj.target_school_id)
    if school:
        out.target_school_code = school.code
        out.target_school_name = school.name
    return out


def list_volunteers(
    db: Session,
    *,
    year: int | None = None,
    candidate_id: int | None = None,
    batch: int | None = None,
    target_school_id: int | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[VolunteerOut]:
    stmt = select(Volunteer)
    count_stmt = select(func.count(Volunteer.id))

    if year is not None:
        stmt = stmt.where(Volunteer.year == year)
        count_stmt = count_stmt.where(Volunteer.year == year)
    if candidate_id is not None:
        stmt = stmt.where(Volunteer.candidate_id == candidate_id)
        count_stmt = count_stmt.where(Volunteer.candidate_id == candidate_id)
    if batch is not None:
        stmt = stmt.where(Volunteer.batch == batch)
        count_stmt = count_stmt.where(Volunteer.batch == batch)
    if target_school_id is not None:
        stmt = stmt.where(Volunteer.target_school_id == target_school_id)
        count_stmt = count_stmt.where(Volunteer.target_school_id == target_school_id)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(Volunteer.candidate_id, Volunteer.batch, Volunteer.vol_order)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    cids = {r.candidate_id for r in rows}
    sids = {r.target_school_id for r in rows}
    candidates = (
        {c.id: c for c in db.scalars(select(Candidate).where(Candidate.id.in_(cids))).all()} if cids else {}
    )
    schools = (
        {s.id: s for s in db.scalars(select(School).where(School.id.in_(sids))).all()} if sids else {}
    )
    return PaginatedResponse[VolunteerOut](
        items=[_to_volunteer_out(db, r, candidates, schools) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_volunteer(db: Session, volunteer_id: int) -> VolunteerOut:
    obj = db.get(Volunteer, volunteer_id)
    if obj is None:
        raise NotFoundError(f"志愿 {volunteer_id} 不存在")
    return _to_volunteer_out(db, obj)


def create_volunteer(db: Session, data: VolunteerCreate) -> VolunteerOut:
    cand = db.get(Candidate, data.candidate_id)
    if cand is None or cand.year != data.year:
        raise DomainValidationError(f"考生 {data.candidate_id} 在 {data.year} 年度不存在")
    school = db.get(School, data.target_school_id)
    if school is None or school.school_type != "HIGH":
        raise DomainValidationError(f"目标学校 {data.target_school_id} 不存在或非高中")

    existing = db.scalars(
        select(Volunteer)
        .where(
            Volunteer.year == data.year,
            Volunteer.candidate_id == data.candidate_id,
            Volunteer.batch == data.batch,
        )
        .order_by(Volunteer.vol_order)
    ).all()

    expected_next = len(existing) + 1
    if data.vol_order != expected_next:
        raise DomainValidationError(
            f"同批志愿序号必须连续，当前应为 {expected_next}，不能直接填报 {data.vol_order}"
        )

    obj = Volunteer(**data.model_dump())
    db.add(obj)
    _commit_or_conflict(db, "创建志愿失败：同批次重复志愿或序号冲突")
    db.refresh(obj)
    return _to_volunteer_out(db, obj, {cand.id: cand}, {school.id: school})


def update_volunteer(db: Session, volunteer_id: int, data: VolunteerUpdate) -> VolunteerOut:
    obj = db.get(Volunteer, volunteer_id)
    if obj is None:
        raise NotFoundError(f"志愿 {volunteer_id} 不存在")
    updates = data.model_dump(exclude_unset=True)
    cid = updates.get("candidate_id", obj.candidate_id)
    batch = updates.get("batch", obj.batch)
    target = updates.get("target_school_id", obj.target_school_id)
    order = updates.get("vol_order", obj.vol_order)
    candidate = db.get(Candidate, cid)
    if candidate is None or candidate.year != obj.year:
        raise DomainValidationError("志愿须关联同年度考生")
    if not db.scalar(select(Plan.id).where(Plan.school_id == target, Plan.year == obj.year, Plan.batch == batch)):
        raise DomainValidationError("目标学校没有该批次招生计划")
    if order > BATCH_VOLUNTEER_LIMIT[batch]:
        raise DomainValidationError("志愿序号超出目标批次限制")
    # Both the source and destination must remain contiguous after a move.
    for owner, group in {(obj.candidate_id, obj.batch), (cid, batch)}:
        orders = list(db.scalars(select(Volunteer.vol_order).where(Volunteer.year == obj.year,
            Volunteer.candidate_id == owner, Volunteer.batch == group, Volunteer.id != obj.id)))
        if (owner, group) == (cid, batch):
            orders.append(order)
        if sorted(orders) != list(range(1, len(orders) + 1)):
            raise DomainValidationError("调整后志愿序号必须从 1 连续排列，请使用整批替换调整顺序")
    for k, v in updates.items():
        setattr(obj, k, v)
    _commit_or_conflict(db, "更新志愿失败：同批次重复志愿或序号冲突")
    db.refresh(obj)
    return _to_volunteer_out(db, obj)


def delete_volunteer(db: Session, volunteer_id: int) -> None:
    obj = db.get(Volunteer, volunteer_id)
    if obj is None:
        raise NotFoundError(f"志愿 {volunteer_id} 不存在")
    year, cand_id, batch, removed_order = obj.year, obj.candidate_id, obj.batch, obj.vol_order
    db.delete(obj)
    db.flush()

    subsequent = db.scalars(
        select(Volunteer)
        .where(
            Volunteer.year == year,
            Volunteer.candidate_id == cand_id,
            Volunteer.batch == batch,
            Volunteer.vol_order > removed_order,
        )
        .order_by(Volunteer.vol_order)
    ).all()
    for item in subsequent:
        item.vol_order -= 1
    _commit_or_conflict(db, "删除志愿失败")


def replace_candidate_batch_volunteers(
    db: Session,
    candidate_id: int,
    batch: int,
    payload: VolunteerBatchReplace,
) -> list[VolunteerOut]:
    if batch not in (1, 2, 3, 4):
        raise DomainValidationError(f"非法批次: {batch}")
    cand = db.get(Candidate, candidate_id)
    if cand is None or cand.year != payload.year:
        raise NotFoundError(f"考生 {candidate_id} 在 {payload.year} 年度不存在")

    limit = BATCH_VOLUNTEER_LIMIT[batch]
    if len(payload.items) > limit:
        raise DomainValidationError(f"第 {batch} 批志愿数量不能超过 {limit}")

    orders = [i.vol_order for i in payload.items]
    if sorted(orders) != list(range(1, len(orders) + 1)):
        raise DomainValidationError("同批志愿序号必须从 1 开始连续且不重复")

    school_ids = [i.target_school_id for i in payload.items]
    if len(school_ids) != len(set(school_ids)):
        raise DomainValidationError("同批次志愿不能重复填报同一所高中")

    schools = (
        {s.id: s for s in db.scalars(select(School).where(School.id.in_(school_ids))).all()}
        if school_ids
        else {}
    )
    for sid in school_ids:
        if sid not in schools or schools[sid].school_type != "HIGH":
            raise DomainValidationError(f"目标学校 {sid} 不存在或非高中")

    existing = db.scalars(
        select(Volunteer).where(
            Volunteer.year == payload.year,
            Volunteer.candidate_id == candidate_id,
            Volunteer.batch == batch,
        )
    ).all()
    for item in existing:
        db.delete(item)
    db.flush()

    created: list[Volunteer] = []
    for item in sorted(payload.items, key=lambda x: x.vol_order):
        v = Volunteer(
            year=payload.year,
            candidate_id=candidate_id,
            batch=batch,
            vol_order=item.vol_order,
            target_school_id=item.target_school_id,
        )
        db.add(v)
        created.append(v)

    _commit_or_conflict(db, "批量保存志愿失败")
    for v in created:
        db.refresh(v)
    return [_to_volunteer_out(db, v, {cand.id: cand}, schools) for v in created]
